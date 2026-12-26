"""Coordinate dependency resolution and resource ownership on one event loop.

DependencyContainer builds on the registration layer. Context variables track the
current invocation and prevent a provider from recursively calling resolve instead of
declaring its dependencies. The container records the AnyIO backend token to reject use
from another loop.

Each resolution attempt tracks active users and newly acquired state. A failed attempt
can roll back when no other attempt overlapped it; otherwise another caller may already
be using a published value. init_resources requires exclusive access for warmup.

The invocation context manager restores the previous context on exit. Successful
detachment transfers cleanup to the scope holder. Use aclose or async context exit for
asynchronous resources; synchronous close cannot drain asynchronous exits.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import Annotated, Any, TypeVar

import anyio
from annotated_doc import Doc

from ..exceptions import DependencyCycleError, FastInvokeError, LifecycleError
from .graph import DependencyKey as DependencyKey
from .graph import _label, _make_key
from .providers import ObjectProvider, ResourceProvider
from .registrations import _Registrations
from .resolver import _Resolution
from .resources import InvocationScope, _State
from .scopes import Scope

T = TypeVar("T")


class DependencyContainer(_Registrations):
    """Resolve explicit provider graphs on a single host event loop."""

    def __init__(self) -> None:
        """Start with no registrations or event-loop ownership."""
        super().__init__()
        self._current: ContextVar[_State | None] = ContextVar("invocation", default=None)
        self._resolving: ContextVar[bool] = ContextVar("resolving", default=False)
        self._backend: object | None = None
        self._epoch = 0
        self._warming = False

    def _check_open(self) -> None:
        """Disallow moving live locks and resources across event loops."""
        if self._base.state.closed:
            raise LifecycleError("Container is closed.")
        token = anyio.lowlevel.current_token()
        if self._backend is not None and token != self._backend:
            raise LifecycleError("Container belongs to another event loop.")
        self._backend = token

    @asynccontextmanager
    async def _attempt(self, warmup: bool = False) -> AsyncIterator[_Resolution]:
        """Guard structural mutation and roll back unshared failed acquisitions."""
        self._check_open()
        owner = self._base.state
        invocation = self._current.get()
        if invocation and invocation.closed:
            raise LifecycleError("Invocation is closed.")
        if self._resolving.get():
            raise DependencyCycleError(
                "Declare provider dependencies with Depends instead of nested resolve()."
            )
        if self._warming or (warmup and owner.active):
            raise LifecycleError("Resource warmup requires exclusive resolution.")
        self._warming = warmup
        token = self._resolving.set(True)
        self._epoch += 1
        epoch = self._epoch if not owner.active else None
        owner.active += 1
        if invocation:
            invocation.active += 1
        attempt = _Resolution(owner, invocation)
        success = False
        try:
            yield attempt
            success = True
        finally:
            try:
                # Other callers may have consumed a newly published child singleton.
                if not success and self._epoch == epoch:
                    self._warming = True
                    await attempt.rollback(sys.exc_info()[1])
            finally:
                self._warming = False
                owner.active -= 1
                if invocation:
                    invocation.active -= 1
                self._resolving.reset(token)

    async def resolve(
        self,
        dependency_type: Annotated[type[T], Doc("Exact runtime type requested by the caller.")],
        *,
        name: Annotated[str | None, Doc("Optional trusted registration name.")] = None,
    ) -> Annotated[T, Doc("The checked value produced by the matching provider.")]:
        """Resolve one exact key according to its singleton, invocation, or transient scope."""
        async with self._attempt() as attempt:
            node = self._view.compile(_make_key(dependency_type, name))
            return await attempt.resolve(node)

    async def init_resources(self) -> None:
        """Warm singleton resources and, inside an invocation, its scoped resources."""
        async with self._attempt(warmup=True) as attempt:
            for key, reg in self._keys().items():
                if isinstance(reg.source, ResourceProvider) and (
                    reg.scope is Scope.SINGLETON
                    or (reg.scope is Scope.INVOCATION and self._current.get())
                ):
                    await attempt.resolve(self._view.compile(key))

    @asynccontextmanager
    async def invocation(
        self,
    ) -> Annotated[
        AsyncIterator[InvocationScope], Doc("A fresh transferable invocation lifetime.")
    ]:
        """Reset the task context on exit, even when cleanup transfers to background work."""
        self._check_open()
        self._invocations += 1

        def finish() -> None:
            """Allow shutdown only after the last detached invocation drains."""
            self._invocations -= 1

        scope = InvocationScope(finish)
        token = self._current.set(scope._state)
        success = False
        try:
            yield scope
            success = True
        finally:
            self._current.reset(token)
            if not success or not scope._detached:
                await scope._close(None if success else sys.exc_info()[1])

    def describe(
        self,
    ) -> Annotated[list[dict[str, Any]], Doc("Value-free registration metadata and graph errors.")]:
        """Inspect the effective graph without executing factories or exposing values."""
        rows: list[dict[str, Any]] = []
        for key, reg in self._keys().items():
            row: dict[str, Any] = {
                "key": _label(key),
                "provider": type(reg.provider).__name__,
                "scope": reg.scope.value,
                "overridden": key in self._view.overrides,
                "initialized": False,
            }
            try:
                node = self._view.compile(key)
                state = node.singletons if reg.scope is Scope.SINGLETON else self._current.get()
                row["initialized"] = isinstance(reg.provider, ObjectProvider) or bool(
                    state and node in state.values
                )
                row["dependencies"] = [_label(edge.node.key) for edge in node.dependencies]
            except FastInvokeError as error:
                row["error"] = error.code
                row["path"] = (
                    error.details.get("path", error.details.get("cycle", []))
                    if error.details
                    else []
                )
            rows.append(row)
        return rows

    async def __aenter__(
        self,
    ) -> Annotated[DependencyContainer, Doc("The open container; initialization remains lazy.")]:
        """Bind to the host loop without starting one."""
        self._check_open()
        return self

    async def __aexit__(
        self,
        exc_type: Annotated[Any, Doc("Primary exception type.")],
        exc: Annotated[BaseException | None, Doc("Primary failure passed to resource managers.")],
        tb: Annotated[Any, Doc("Original traceback.")],
    ) -> None:
        """Close with primary exception information for resource managers."""
        await self._shutdown(exc)

    async def aclose(self) -> None:
        """Release all container resources once after invocations drain."""
        await self._shutdown(None)

    async def _shutdown(self, error: BaseException | None) -> None:
        """Reject new resolutions before starting asynchronous cleanup."""
        state = self._base.state
        if state.closed:
            return
        self._check_open()
        self._idle()
        state.closed = True
        state.values.clear()
        state.locks.clear()
        await state.release(primary=error)

    def close(self) -> None:
        """Close sync resources only; reject pending async cleanup without losing it."""
        if not self._base.state.closed:
            self._idle()
            self._base.state.close()
