"""Acquire managed dependencies and unwind their cleanup callbacks.

The internal state groups cached values, locks and exit stacks. Resource factories may
return synchronous or asynchronous context managers or generators. Each successful entry
records an exit stack. Releasing a suffix supports rollback; releasing all stacks shuts
resources down in reverse acquisition order.

Asynchronous release shields cleanup from AnyIO cancellation. Ordinary cleanup errors
are collected and can be reported together with the original operation failure.
InvocationScope tracks its event loop and outstanding resolutions. detach transfers
responsibility for a successful invocation to a caller that must later await aclose.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import inspect
import sys
from collections.abc import Callable
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
    ExitStack,
    asynccontextmanager,
    contextmanager,
)
from dataclasses import dataclass, field
from typing import Annotated, Any

import anyio
from annotated_doc import Doc

from ..exceptions import LifecycleError, ResourceInitializationError, ResourceShutdownError
from .providers import FactoryProvider

if sys.version_info < (3, 11):
    from exceptiongroup import ExceptionGroup  # pyright: ignore[reportMissingImports]  # 3.10 only


@dataclass
class _State:
    """Keep one lifetime's checked values, single-flight locks and release stacks."""

    values: dict[Any, Any] = field(default_factory=dict)
    locks: dict[Any, anyio.Lock] = field(default_factory=dict)
    exits: list[ExitStack | AsyncExitStack] = field(default_factory=list)
    active: int = 0
    closed: bool = False

    async def enter(self, factory: FactoryProvider[Any], kwargs: dict[str, Any]) -> Any:
        """Normalize raw generators without entering a context before it has an owner."""
        try:
            raw = await factory.provide_with(**kwargs)
            manager = raw
            if inspect.isasyncgen(raw):
                manager = asynccontextmanager(lambda: raw)()
            elif inspect.isgenerator(raw):
                manager = contextmanager(lambda: raw)()
            if isinstance(manager, AbstractAsyncContextManager):
                stack = AsyncExitStack()
                value = await stack.enter_async_context(manager)
            elif isinstance(manager, AbstractContextManager):
                stack = ExitStack()
                value = stack.enter_context(manager)
            else:
                raise TypeError("A resource must return a context manager or generator.")
            self.exits.append(stack)
            return value
        except Exception as error:
            raise ResourceInitializationError("Resource acquisition failed.") from error

    def close(self) -> None:
        """Preflight every release so sync shutdown never partially drains async resources."""
        if any(isinstance(stack, AsyncExitStack) for stack in self.exits):
            raise LifecycleError("Asynchronous resources require await container.aclose().")
        self.closed = True
        errors: list[Exception] = []
        while self.exits:
            stack = self.exits.pop()
            if isinstance(stack, ExitStack):
                try:
                    stack.close()
                except Exception as error:
                    errors.append(error)
        self.values.clear()
        self.locks.clear()
        _raise_errors(errors)

    async def release(self, start: int = 0, primary: BaseException | None = None) -> None:
        """Drain every acquired resource, preserving concurrent primary and teardown failures."""
        errors: list[Exception] = []
        with anyio.CancelScope(shield=True):
            while len(self.exits) > start:
                stack = self.exits.pop()
                try:
                    if isinstance(stack, AsyncExitStack):
                        await stack.__aexit__(
                            type(primary) if primary else None,
                            primary,
                            primary.__traceback__ if primary else None,
                        )
                    else:
                        stack.__exit__(
                            type(primary) if primary else None,
                            primary,
                            primary.__traceback__ if primary else None,
                        )
                except Exception as error:
                    errors.append(error)
        _raise_errors(errors, primary)


def _raise_errors(errors: list[Exception], primary: BaseException | None = None) -> None:
    """Preserve a control-flow exception and make all release failures observable."""
    if not errors:
        return
    failure = ResourceShutdownError("Resource shutdown failed.")
    failure.__cause__ = (
        errors[0] if len(errors) == 1 else ExceptionGroup("Cleanup failures", errors)
    )
    if isinstance(primary, Exception):
        raise ExceptionGroup("Operation and cleanup failed", [primary, failure])
    if primary is not None:
        raise primary from failure
    raise failure


class InvocationScope:
    """Transferable handle for resources retained through background work."""

    def __init__(
        self, finish: Annotated[Callable[[], None], Doc("Notify the container after cleanup.")]
    ) -> None:
        """Allocate a private invocation cache shared by structured child tasks."""
        self._state = _State()
        self._backend = anyio.lowlevel.current_token()
        self._finish = finish
        self._detached = False

    def detach(self) -> None:
        """Retain resources after a successful context exit until explicit aclose."""
        if self._state.closed:
            raise LifecycleError("Invocation is closed.")
        self._detached = True

    async def aclose(self) -> None:
        """Release the invocation exactly once after background tasks finish."""
        await self._close(None)

    async def _close(self, primary: BaseException | None) -> None:
        """Do not release resources out from under active child resolutions."""
        if self._state.closed:
            return
        if self._backend != anyio.lowlevel.current_token():
            raise LifecycleError("Invocation belongs to another event loop.")
        if self._state.active:
            raise LifecycleError("Invocation still has active resolutions.")
        self._state.closed = True
        try:
            await self._state.release(primary=primary)
        finally:
            self._state.values.clear()
            self._state.locks.clear()
            self._finish()
