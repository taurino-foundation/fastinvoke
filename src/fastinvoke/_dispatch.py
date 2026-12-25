"""Bind validated arguments to invocation-scoped resources."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import anyio

from .background import BackgroundTasks
from .commands import CompiledCommand
from .datastructures import UploadFile
from .exceptions import CommandErrorCode, CommandException
from .execution import ExecutionMode
from .protocol import InvokeResponse
from .validation import to_wire

if TYPE_CHECKING:
    from .command_registry import CommandRegistry


async def execute(
    registry: CommandRegistry[Any],
    cmd: CompiledCommand,
    mode: ExecutionMode,
    args: dict[str, Any],
    files: Mapping[str, UploadFile] | None,
) -> InvokeResponse:
    """Validate before acquiring resources and transfer ownership only on success."""
    bound = await cmd.validate(args, files)
    tasks = BackgroundTasks()
    if cmd.context:
        if not registry._bound:
            raise CommandException(CommandErrorCode.INTERNAL_ERROR, "Command context is not bound.")
        bound[cmd.context] = registry._context
    if cmd.background:
        bound[cmd.background] = tasks
    async with registry.container.invocation() as scope:

        async def inject(key: str) -> None:
            """Resolve one trusted parameter inside the current invocation."""
            kind, name = cmd.dependencies[key]
            bound[key] = await registry.container.resolve(kind, name=name)

        if len(cmd.dependencies) > 1:
            async with anyio.create_task_group() as group:
                for key in cmd.dependencies:
                    group.start_soon(inject, key)
        elif cmd.dependencies:
            await inject(next(iter(cmd.dependencies)))
        result = await registry.engine.run(cmd.func, bound, mode, join_thread=True)
        reply = InvokeResponse(ok=True, data=to_wire(result))
        if tasks.tasks:

            async def drain() -> None:
                """Release the transferred lease even on cancellation or callback failure."""
                try:
                    await tasks()
                finally:
                    try:
                        with anyio.CancelScope(shield=True):
                            await scope.aclose()
                    finally:
                        registry._busy -= 1

            reply.attach_background(drain)
            scope.detach()
            registry._busy += 1
        return reply
