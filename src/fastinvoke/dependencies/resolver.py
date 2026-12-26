"""Resolve compiled provider graphs under container and invocation lifetimes.

A resolution attempt creates transient values directly. Cached nodes use a per-node
AnyIO lock and a second cache check so competing tasks can share one successful
construction. Invocation-scoped nodes require an active invocation. Independent child
parameters can resolve concurrently before the parent factory receives its keywords.

Managed exits are staged until the result passes its runtime type check. The attempt
records new cache entries and exit positions for rollback. CompiledDependencyGraph
retains the root key and registration generation, checks for stale plans and resolves
through the current container view so active overrides are respected.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Annotated, Any, Generic, TypeVar

import anyio
from annotated_doc import Doc

from ..exceptions import FastInvokeError, LifecycleError
from .graph import DependencyKey, _check_value, _CompiledNode, _label, _make_key
from .providers import ResourceProvider, _run_provider
from .resources import _State
from .scopes import Scope

if TYPE_CHECKING:
    from .container import DependencyContainer
if sys.version_info < (3, 11):
    from exceptiongroup import ExceptionGroup  # pyright: ignore[reportMissingImports]  # 3.10 only

T = TypeVar("T")


class _Resolution:
    """Record new cache entries for rollback on exclusive initialization failure."""

    def __init__(self, owner: _State, invocation: _State | None) -> None:
        """Snapshot cleanup boundaries without copying caches."""
        self.owner = owner
        self.invocation = invocation
        self.created: list[tuple[_State, _CompiledNode]] = []
        self.starts = [(state, len(state.exits)) for state in (owner, invocation) if state]

    async def rollback(self, error: BaseException | None) -> None:
        """Undo this attempt's values before unwinding their resources."""
        for state, node in self.created:
            state.values.pop(node, None)
        failures: list[Exception] = []
        for state, start in reversed(self.starts):
            try:
                await state.release(start, error)
            except Exception as failure:
                failures.append(failure)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise ExceptionGroup("Rollback failed", failures)

    async def resolve(self, node: _CompiledNode) -> Any:
        """Serialize only initializers for the same key and cache valid values only."""
        scope = node.registration.scope
        if scope is Scope.TRANSIENT:
            return await self._create(node)
        state = node.singletons if scope is Scope.SINGLETON else self.invocation
        if state is None:
            raise LifecycleError("Invocation dependencies require container.invocation().")
        if node not in state.values:
            if node not in state.locks:
                state.locks[node] = anyio.Lock()
            async with state.locks[node]:
                if node not in state.values:
                    state.values[node] = await self._create(node)
                    self.created.append((state, node))
        return state.values[node]

    async def _create(self, node: _CompiledNode) -> Any:
        """Resolve independent children in parallel and validate before publication."""
        reg = node.registration
        kwargs: dict[str, Any] = {}

        async def child(name: str, dependency: _CompiledNode) -> None:
            """Store a resolved argument under its trusted signature name."""
            try:
                kwargs[name] = await self.resolve(dependency)
            except FastInvokeError as error:
                if isinstance(error.details, dict):
                    path = error.details.get("path", [_label(dependency.key)])
                    error.details = {**error.details, "path": [_label(node.key), *path]}
                raise

        if len(node.dependencies) == 1:
            edge = node.dependencies[0]
            await child(edge.parameter_name, edge.node)
        elif node.dependencies:
            try:
                async with anyio.create_task_group() as group:
                    for edge in node.dependencies:
                        group.start_soon(child, edge.parameter_name, edge.node)
            except ExceptionGroup as errors:
                if len(errors.exceptions) == 1:
                    failure = errors.exceptions[0]
                    raise failure from failure.__cause__
                raise
        owner = self.owner if reg.scope is Scope.SINGLETON else self.invocation or self.owner
        pending = _State()
        try:
            if isinstance(reg.source, ResourceProvider):
                value = await pending.enter(reg.source.source, kwargs)
            elif reg.factory is not None:
                value = await reg.factory.provide_with(**kwargs)
            else:
                value = await _run_provider(reg.source)
            _check_value(node.key.dependency_type, value)
        except FastInvokeError as error:
            if error.details is None or isinstance(error.details, dict):
                error.details = {**(error.details or {}), "dependency": _label(node.key)}
            await pending.release(primary=error)
            raise
        owner.exits.extend(pending.exits)
        return value


class CompiledDependencyGraph(Generic[T]):
    """Immutable signature graph reusable for repeated asynchronous resolution."""

    def __init__(
        self,
        container: Annotated[DependencyContainer, Doc("Owning container.")],
        root: Annotated[_CompiledNode, Doc("Compiled root.")],
        generation: Annotated[int, Doc("Registration version.")],
    ) -> None:
        """Bind the graph to one container registration generation."""
        self._container = container
        self._root = root.key
        self._generation = generation

    def validate(self) -> None:
        """Confirm the graph still matches its container's current registrations."""
        if self._container._generation != self._generation:
            raise LifecycleError("Dependency graph is stale; recompile after registration changes.")
        self._container._view.compile(self._root)

    def traverse(
        self,
    ) -> Annotated[tuple[DependencyKey, ...], Doc("Unique graph keys in depth-first order.")]:
        """Return unique dependency keys in deterministic depth-first order."""
        self.validate()
        ordered: list[DependencyKey] = []
        visited: set[DependencyKey] = set()
        pending = [self._container._view.compile(self._root)]
        while pending:
            node = pending.pop()
            if node.key in visited:
                continue
            visited.add(node.key)
            ordered.append(node.key)
            pending.extend(edge.node for edge in reversed(node.dependencies))
        return tuple(ordered)

    async def resolve(
        self,
    ) -> Annotated[T, Doc("Resolve this graph using its container and current context.")]:
        """Resolve the root from compiled signatures without repeating reflection."""
        self.validate()
        return await self._container.resolve(self._root.dependency_type, name=self._root.name)


class DependencyResolver:
    """Compile trusted factory annotations into reusable dependency graphs."""

    def __init__(self, container: Annotated[DependencyContainer, Doc("Owning container.")]) -> None:
        """Bind compilation and graph resolution to one independent container."""
        self._container = container

    def compile(
        self,
        dependency_type: Annotated[type[T], Doc("Registered root type for the graph.")],
        *,
        name: Annotated[str | None, Doc("Optional trusted root registration name.")] = None,
    ) -> Annotated[
        CompiledDependencyGraph[T],
        Doc("A validated graph bound to the current registration generation."),
    ]:
        """Analyze providers once and reject missing, cyclic, or captive scopes early."""
        root = self._container._view.compile(_make_key(dependency_type, name))
        return CompiledDependencyGraph(self._container, root, self._container._generation)
