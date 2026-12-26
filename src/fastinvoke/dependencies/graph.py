"""Compile explicit provider dependencies into a graph for each registration view.

DependencyKey pairs a concrete runtime type with an optional name. Registration metadata
is computed lazily from provider signatures. Annotated parameters marked with Depends
become named edges; an unmarked required factory argument cannot be supplied implicitly.

A view follows these edges recursively, checking missing registrations, cycles and
attempts to retain a shorter-lived dependency. Compiled nodes record transitive keys so
a replacement can invalidate affected plans and caches. An override view can reuse a
parent node when all its registrations are unchanged.

Compilation describes construction without calling factories. The resolver uses the
separate runtime value check before publishing a provider result.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from functools import cached_property
from typing import Annotated, Any, get_args, get_origin, get_type_hints

from annotated_doc import Doc

from .._dataclass import dataclass
from ..exceptions import (
    DependencyCycleError,
    DependencyNotFoundError,
    DependencyTypeError,
    InvalidRegistrationError,
    ScopeViolationError,
)
from .markers import Depends
from .providers import FactoryProvider, Provider, ResourceProvider, SingletonProvider
from .resources import _State
from .scopes import Scope


@dataclass(frozen=True, slots=True)
class DependencyKey:
    """Identify a registration by exact runtime type and optional trusted name."""

    dependency_type: Annotated[type[Any], Doc("Exact runtime key type.")]
    name: Annotated[str | None, Doc("Trusted optional key qualifier.")]


@dataclass(frozen=True)
class _Registration:
    """Pair a provider with the lifetime selected by its registering application."""

    provider: Provider[Any]
    scope: Scope

    @cached_property
    def source(self) -> Provider[Any]:
        """Use container caching rather than a standalone provider's shared cache."""
        source = self.provider
        while isinstance(source, SingletonProvider):
            source = source.source
        return source

    @cached_property
    def factory(self) -> FactoryProvider[Any] | None:
        """Find the initializer whose parameters participate in the graph."""
        source = self.source
        if isinstance(source, ResourceProvider):
            return source.source
        return source if isinstance(source, FactoryProvider) else None

    @cached_property
    def parameters(self) -> tuple[tuple[str, type[Any], str | None], ...]:
        """Reflect a registration once even when override contexts change."""
        return _dependencies(self.factory.factory) if self.factory else ()


_SCOPE_RANK = {Scope.TRANSIENT: 0, Scope.INVOCATION: 1, Scope.SINGLETON: 2}


@dataclass(frozen=True, slots=True)
class _DependencyParameter:
    """Connect one provider parameter to its precompiled child node."""

    parameter_name: str
    node: _CompiledNode


@dataclass(frozen=True, slots=True, eq=False)
class _CompiledNode:
    """Store a registration and its already-analyzed dependency parameters."""

    key: DependencyKey
    registration: _Registration
    dependencies: tuple[_DependencyParameter, ...]

    singletons: _State
    keys: frozenset[DependencyKey]


class _View:
    """Cache compiled nodes for one effective set of trusted overrides."""

    def __init__(
        self,
        base: dict[DependencyKey, _Registration],
        overrides: dict[DependencyKey, _Registration] | None = None,
        parent: _View | None = None,
    ) -> None:
        """Use fresh singleton storage only for graphs affected by this layer."""
        self.base = base
        self.overrides = overrides or {}
        self.parent = parent
        self.nodes: dict[DependencyKey, _CompiledNode] = {}
        self.state = _State()

    def registration(self, key: DependencyKey) -> _Registration | None:
        """Select an override before the base provider."""
        return self.overrides.get(key, self.base.get(key))

    def compile(self, key: DependencyKey, parents: tuple[DependencyKey, ...] = ()) -> _CompiledNode:
        """Validate complete paths before acquiring any asynchronous locks."""
        if key in self.nodes:
            return self.nodes[key]
        path = (*parents, key)
        if key in parents:
            labels = [_label(item) for item in path]
            raise DependencyCycleError(
                "Dependency cycle detected: " + " -> ".join(labels), details={"cycle": labels}
            )
        reg = self.registration(key)
        if reg is None:
            labels = [_label(item) for item in path]
            raise DependencyNotFoundError(
                "No provider is registered for " + " -> ".join(labels), details={"path": labels}
            )
        edges: list[_DependencyParameter] = []
        keys = {key}
        for param, typ, name in reg.parameters:
            child = self.compile(_make_key(typ, name), path)
            if _SCOPE_RANK[reg.scope] > _SCOPE_RANK[child.registration.scope]:
                labels = [_label(item) for item in (*path, child.key)]
                raise ScopeViolationError(
                    "Invalid lifetime path: "
                    + " -> ".join(labels)
                    + f" ({reg.scope.value} cannot retain {child.registration.scope.value}).",
                    details={"path": labels},
                )
            edges.append(_DependencyParameter(param, child))
            keys.update(child.keys)
        if self.parent and all(
            self.registration(item) is self.parent.registration(item) for item in keys
        ):
            node = self.parent.compile(key)
        else:
            node = _CompiledNode(key, reg, tuple(edges), self.state, frozenset(keys))
        self.nodes[key] = node
        return node

    def invalidate(self, key: DependencyKey) -> None:
        """Evict all cached dependents without disturbing unrelated singletons."""
        for root, node in tuple(self.nodes.items()):
            if key in node.keys:
                del self.nodes[root]
                self.state.values.pop(node, None)
                self.state.locks.pop(node, None)


def _dependencies(
    factory: Callable[..., Any],
) -> tuple[tuple[str, type[Any], str | None], ...]:
    """Extract only explicit Depends markers while preserving other annotations."""
    try:
        try:
            signature = inspect.signature(factory)
        except ValueError:
            if isinstance(factory, type) and factory.__module__ == "builtins":
                return ()
            raise
        hint_target = factory.__init__ if isinstance(factory, type) else inspect.unwrap(factory)
        if not getattr(hint_target, "__annotations__", None):
            hint_target = factory.__call__  # type: ignore[attr-defined]
        hints = (
            get_type_hints(hint_target, include_extras=True)
            if getattr(hint_target, "__annotations__", None)
            else {}
        )
    except Exception as error:
        raise InvalidRegistrationError(
            "Provider signature annotations could not be resolved.",
            details={"provider_type": type(factory).__name__},
        ) from error
    dependencies: list[tuple[str, type[Any], str | None]] = []
    for parameter in signature.parameters.values():
        if parameter.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        annotation = hints.get(parameter.name, parameter.annotation)
        markers = _depends_markers(annotation)
        if not markers:
            if parameter.default is inspect.Parameter.empty:
                raise InvalidRegistrationError(
                    f"Required provider parameter {parameter.name!r} must use Annotated[..., Depends()]."
                )
            continue
        if len(markers) != 1:
            raise InvalidRegistrationError(
                f"Provider parameter {parameter.name!r} has duplicate Depends markers."
            )
        if parameter.default is not inspect.Parameter.empty:
            raise InvalidRegistrationError(
                f"Provider parameter {parameter.name!r} cannot combine Depends with a default."
            )
        if parameter.kind is inspect.Parameter.POSITIONAL_ONLY:
            raise InvalidRegistrationError("Dependency parameters must accept keyword arguments.")
        dependency_type = _annotated_type(annotation)
        if (
            not isinstance(dependency_type, type)
            or dependency_type is Any
            or get_origin(dependency_type) is not None
        ):
            raise InvalidRegistrationError(
                f"Dependency parameter {parameter.name!r} must use a concrete runtime type."
            )
        dependencies.append((parameter.name, dependency_type, markers[0].name))
    return tuple(dependencies)


def _label(key: DependencyKey) -> str:
    """Format a registration key for safe graph diagnostics."""
    suffix = f"[{key.name}]" if key.name is not None else ""
    return f"{key.dependency_type.__name__}{suffix}"


def _depends_markers(annotation: Any) -> list[Depends]:
    """Return every explicit marker regardless of its Annotated metadata position."""
    if get_origin(annotation) is not Annotated:
        return []
    return [metadata for metadata in get_args(annotation)[1:] if isinstance(metadata, Depends)]


def _annotated_type(annotation: Any) -> Any:
    """Return the declared type beneath Annotated without dropping its other metadata."""
    if get_origin(annotation) is Annotated:
        return get_args(annotation)[0]
    return annotation


def _make_key(dependency_type: type[Any], name: str | None) -> DependencyKey:
    """Validate and build a concrete runtime registration key."""
    if (
        not isinstance(dependency_type, type)
        or dependency_type is Any
        or get_origin(dependency_type) is not None
    ):
        raise InvalidRegistrationError("Dependency keys must be concrete runtime types.")
    if name is not None and not isinstance(name, str):
        raise InvalidRegistrationError("Dependency names must be strings or None.")
    return DependencyKey(dependency_type, name)


def _check_value(dependency_type: type[Any], value: Any) -> None:
    """Reject values that do not satisfy the exact key's runtime type."""
    try:
        matches = isinstance(value, dependency_type)
    except TypeError as error:
        raise InvalidRegistrationError("Dependency key is not runtime-checkable.") from error
    if not matches:
        raise DependencyTypeError(f"Expected an instance of {dependency_type.__name__}.")
