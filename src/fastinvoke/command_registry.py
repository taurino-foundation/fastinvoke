"""Register typed command handlers and coordinate request dispatch.

CommandRegistry stores each compiled signature with its execution mode. The decorator
returns the original function, while register supports an explicit public name.
Registration rejects duplicate or reserved names and prevents process handlers from
relying on host injections or uploads. bind associates one host context with the
registry.

dispatch validates the request envelope before entering the command error boundary.
Before hooks receive mutable arguments ahead of command validation. The dispatcher binds
inputs and runs the handler; ordinary failures are translated into responses. After
hooks observe snapshots, and their ordinary failures are logged without replacing the
reply.

The busy count protects configuration and shutdown while calls or deferred work remain
outstanding. close resets the registry for reuse; aclose permanently closes it and
awaits shutdown of owned resources. Injected containers and engines remain the
responsibility of their owners.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from time import perf_counter
from typing import Annotated, Any, Generic, TypeVar

import anyio
from annotated_doc import Doc
from typing_extensions import Self

from ._dispatch import execute
from .commands import CompiledCommand, compile_command
from .concurrency import invoke
from .datastructures import File, UploadFile
from .dependencies import DependencyContainer, Depends
from .errors import Mapper, failure, log
from .exceptions import (
    CommandErrorCode,
    CommandException,
    DuplicateRegistrationError,
    InvalidRegistrationError,
    LifecycleError,
)
from .execution import ExecutionEngine, ExecutionMode, validate_execution
from .protocol import InvokeRequest, InvokeResponse

__all__ = [
    "CommandErrorCode",
    "CommandException",
    "CommandRegistry",
    "CompiledCommand",
    "DependencyContainer",
    "Depends",
    "File",
    "InvokeRequest",
    "InvokeResponse",
    "UploadFile",
]
C = TypeVar("C")
F = TypeVar("F", bound=Callable[..., Any])
E = TypeVar("E", bound=Exception)
Name = Annotated[str, Doc("Registered method name.")]
Mode = Annotated[ExecutionMode, Doc("Host-selected execution policy; never taken from args.")]


class CommandRegistry(Generic[C]):
    """Own default services and borrow explicitly supplied containers and engines."""

    def __init__(
        self,
        *,
        context_type: Annotated[type[C] | None, Doc("Exact automatic injection type.")] = None,
        container: Annotated[DependencyContainer | None, Doc("Borrowed services.")] = None,
        engine: Annotated[ExecutionEngine | None, Doc("Borrowed execution engine.")] = None,
        debug: Annotated[bool, Doc("Log local failure classes, never raw arguments.")] = False,
        enable_tracing: Annotated[bool, Doc("Log dispatch duration at debug level.")] = True,
    ) -> None:
        """Configure a single-loop registry without starting the host backend."""
        if context_type is not None and (not isinstance(context_type, type) or context_type is Any):
            raise InvalidRegistrationError("Expected a concrete context type.")
        self._configured = self._type = context_type
        self._bound = False
        self._context: C | None = None
        self._own_container = container is None
        self._own_engine = engine is None
        self.container = container if container is not None else DependencyContainer()
        self.engine = engine if engine is not None else ExecutionEngine()
        self._commands: dict[str, tuple[CompiledCommand, ExecutionMode]] = {}
        self._before: list[Callable[..., Any]] = []
        self._after: list[Callable[..., Any]] = []
        self._mappers: dict[type[Exception], Mapper] = {}
        self._debug = debug
        self._trace = enable_tracing
        self._busy = 0
        self._closed = False

    @property
    def context_type(self) -> type[C] | None:
        """Return the configured or inferred host type."""
        return self._type

    @property
    def context_bound(self) -> bool:
        """Distinguish a bound None from a missing context."""
        return self._bound

    def _idle(self) -> None:
        """Reject mutation and shutdown during commands or outstanding responses."""
        if self._busy or self._closed:
            raise LifecycleError("Registry is busy or closed.")

    def bind(self, context: Annotated[C, Doc("Host object shared by handlers.")]) -> None:
        """Bind once; infer only before signatures have been compiled."""
        self._idle()
        if self._bound or (self._type is None and self._commands):
            raise LifecycleError("Bind once before registration or configure context_type.")
        if self._type is None:
            self._type = type(context)
        elif not isinstance(context, self._type):
            raise InvalidRegistrationError("Incompatible context type.")
        self._context = context
        self._bound = True

    def before(self, hook: Annotated[F, Doc("Receives method and mutable arguments.")]) -> F:
        """Register a pre-validation hook; errors abort execution."""
        self._idle()
        self._before.append(hook)
        return hook

    def after(self, hook: Annotated[F, Doc("Receives method, args and response snapshot.")]) -> F:
        """Observe outcomes without altering them."""
        self._idle()
        self._after.append(hook)
        return hook

    def map_error(
        self,
        kind: Annotated[type[E], Doc("Application error class.")],
        mapper: Annotated[
            Callable[[E], CommandException], Doc("Return explicitly public details.")
        ],
    ) -> None:
        """Register a trusted error mapper selected by Python MRO."""
        self._idle()
        self._mappers[kind] = mapper

    def command(
        self,
        name: Annotated[str | None, Doc("Defaults to the function name.")] = None,
        *,
        execution: Mode = ExecutionMode.AUTO,
    ) -> Annotated[Callable[[F], F], Doc("Identity decorator preserving the handler signature.")]:
        """Compile a handler without wrapping it."""

        def decorate(func: F) -> F:
            """Publish the handler only after all checks pass."""
            self.register(func.__name__ if name is None else name, func, execution=execution)
            return func

        return decorate

    def register(
        self,
        name: Name,
        func: Annotated[Callable[..., Any], Doc("Trusted command handler.")],
        *,
        execution: Mode = ExecutionMode.AUTO,
    ) -> None:
        """Reject duplicates and prevent implicit process transfer of host services."""
        self._idle()
        if not isinstance(name, str) or not name.strip() or name.startswith("taurino."):
            raise InvalidRegistrationError("Invalid or reserved command name.")
        if name in self._commands:
            raise DuplicateRegistrationError("Duplicate command: " + name)
        cmd = compile_command(func, self._type)
        validate_execution(func, execution)
        if execution is ExecutionMode.PROCESS and (
            cmd.context or cmd.background or cmd.dependencies or cmd.describe().get("files")
        ):
            raise InvalidRegistrationError("Process commands accept only explicit data.")
        self._commands[name] = (cmd, execution)

    def registered_keys(self) -> set[str]:
        """Copy method names for host registration."""
        return set(self._commands)

    def is_registered(self, name: Name) -> bool:
        """Check exact membership."""
        return name in self._commands

    def list_commands(self) -> list[str]:
        """Return method names in lexical order."""
        return sorted(self._commands)

    def describe(self) -> dict[str, Any]:
        """Return trusted host metadata without initializing services."""
        return {
            key: {**cmd.describe(), "execution": mode.value}
            for key, (cmd, mode) in self._commands.items()
        }

    async def dispatch(
        self,
        request: Annotated[
            InvokeRequest | Mapping[str, Any], Doc("Canonical or legacy input envelope.")
        ],
        *,
        files: Annotated[Mapping[str, UploadFile] | None, Doc("Caller-owned uploads.")] = None,
    ) -> Annotated[InvokeResponse, Doc("Drain run_background in a transport finally block.")]:
        """Reject malformed envelopes outside the response boundary. Propagate cancellation."""
        req = InvokeRequest.from_any(
            request.model_dump() if isinstance(request, InvokeRequest) else request
        )
        start = perf_counter()
        args = req.args or {}
        self._busy += 1
        try:
            try:
                if self._closed:
                    raise LifecycleError("Closed registry.")
                if req.method not in self._commands:
                    raise CommandException(CommandErrorCode.NO_HANDLER, "Unknown command.")
                for hook in self._before:
                    await invoke(hook, req.method, args)
                cmd, mode = self._commands[req.method]
                reply = await execute(self, cmd, mode, args, files)
            except Exception as exc:
                if self._debug:
                    log.debug("Dispatch failure: %s", type(exc).__name__)
                reply = await failure(exc, self._mappers)
            delivered = False
            try:
                for hook in self._after:
                    try:
                        await invoke(hook, req.method, args, reply.model_dump(mode="json"))
                    except Exception as exc:
                        log.error("After-hook failed: %s", type(exc).__name__)
                if self._trace:
                    log.debug(
                        "Command completed ok=%s elapsed_ms=%.3f",
                        reply.ok,
                        1000 * (perf_counter() - start),
                    )
                delivered = True
                return reply
            finally:
                if not delivered:
                    await reply.run_background()
        finally:
            self._busy -= 1

    def _reset(self) -> None:
        """Release handler references and restore the constructor context type."""
        self._commands.clear()
        self._before.clear()
        self._after.clear()
        self._mappers.clear()
        self._context = None
        self._bound = False
        self._type = self._configured

    def close(self) -> None:
        """Reset an idle registry; use aclose for live asynchronous resources."""
        self._idle()
        if self._own_container:
            self.container.clear()
        if self._own_engine:
            self.engine.close()
            self.engine = ExecutionEngine()
        self._reset()

    async def aclose(self) -> None:
        """Permanently retire owned services after all responses have drained."""
        if self._closed:
            return
        self._idle()
        self._closed = True
        with anyio.CancelScope(shield=True):
            try:
                if self._own_container:
                    await self.container.aclose()
            finally:
                self._reset()
                if self._own_engine:
                    await self.engine.aclose()

    async def __aenter__(self) -> Self:
        """Enter an idle host lifetime."""
        self._idle()
        return self

    async def __aexit__(self, *exc: object) -> None:
        """Retire the registry on every exit path."""
        await self.aclose()
