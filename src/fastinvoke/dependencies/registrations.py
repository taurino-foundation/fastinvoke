"""Maintain dependency registrations and context-local replacement views.

The container inherits these operations to associate typed keys with providers and
scopes. register defaults to transient resolution, register_singleton checks a supplied
instance and register_factory caches its result as a singleton. Base changes require an
idle container and advance the graph generation.

override installs a view in a ContextVar and restores the previous token on exit,
allowing nested substitutions without rewriting the base mapping. reset_overrides
changes the active view. validate and traverse compile registrations to inspect their
dependencies without constructing services. Clearing registrations is distinct from
shutting down resources.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Annotated, Any, TypeVar, cast

from annotated_doc import Doc

from ..exceptions import DependencyTypeError, InvalidRegistrationError, LifecycleError
from .graph import DependencyKey, _check_value, _make_key, _Registration, _View
from .providers import Factory, ObjectProvider, Provider, SingletonProvider, _as_provider
from .scopes import Scope

T = TypeVar("T")


class _Registrations:
    """Manage versioned base registrations and context-local overlays."""

    def __init__(self) -> None:
        """Create a fresh namespace per container."""
        self._base = _View({})
        self._overlay: ContextVar[_View | None] = ContextVar("dependency_view", default=None)
        self._generation = 0
        self._invocations = 0
        self._layers = 0

    @property
    def _view(self) -> _View:
        """Return the active override graph or the base graph."""
        view = self._overlay.get()
        if view and view.state.closed:
            raise LifecycleError("Override context has expired.")
        return view or self._base

    def _idle(self) -> None:
        """Forbid structural mutation during use and after shutdown."""
        if self._base.state.closed or self._base.state.active or self._invocations or self._layers:
            raise LifecycleError("Container is active or closed.")

    def register(
        self,
        dependency_type: Annotated[
            type[T], Doc("Exact runtime type used as the registration key.")
        ],
        provider: Annotated[Provider[T] | Factory[T], Doc("A provider or factory.")],
        *,
        scope: Annotated[Scope, Doc("Cache lifetime for this registration.")] = Scope.TRANSIENT,
        name: Annotated[
            str | None, Doc("Optional trusted name for a second registration of this type.")
        ] = None,
    ) -> None:
        """Register or replace one provider without initializing it."""
        key = _make_key(dependency_type, name)
        if not isinstance(scope, Scope):
            raise InvalidRegistrationError("scope must be a Scope value.")
        resolved_provider = _as_provider(provider)
        if scope is not Scope.SINGLETON and isinstance(resolved_provider, SingletonProvider):
            raise InvalidRegistrationError("A SingletonProvider requires Scope.SINGLETON.")
        self._idle()
        self._base.base[key] = _Registration(resolved_provider, scope)
        self._generation += 1
        self._base.invalidate(key)

    def register_singleton(
        self,
        dependency_type: Annotated[
            type[T], Doc("Exact runtime type used as the registration key.")
        ],
        instance: Annotated[T, Doc("The already-created instance to reuse in this container.")],
        *,
        name: Annotated[str | None, Doc("Optional trusted name for the registration.")] = None,
    ) -> None:
        """Register an exact object instance and reject invalid types immediately."""
        _make_key(dependency_type, name)
        _check_value(dependency_type, instance)
        self.register(dependency_type, ObjectProvider(instance), scope=Scope.SINGLETON, name=name)

    def register_factory(
        self,
        dependency_type: Annotated[type[T], Doc("Exact runtime type produced by the factory.")],
        factory: Annotated[Factory[T], Doc("A lazy sync or async factory.")],
        *,
        name: Annotated[str | None, Doc("Optional trusted name for the registration.")] = None,
    ) -> None:
        """Preserve the established API's singleton-cached factory semantics."""
        self.register(dependency_type, factory, scope=Scope.SINGLETON, name=name)

    @contextmanager
    def override(
        self,
        dependency_type: Annotated[type[T], Doc("Exact type key being overridden.")],
        replacement: Annotated[
            Provider[T] | Factory[T] | T,
            Doc("An instance, provider, or sync/async factory."),
        ],
        *,
        name: Annotated[str | None, Doc("Optional trusted name of the registration.")] = None,
    ) -> Annotated[Iterator[None], Doc("Temporary context-local binding.")]:
        """Temporarily override one key in this execution context and nested children."""
        key = _make_key(dependency_type, name)
        provider = self._override_provider(dependency_type, replacement)
        current = self._view
        prior = current.registration(key)
        scope = prior.scope if prior else Scope.SINGLETON
        if isinstance(provider, SingletonProvider) and scope is not Scope.SINGLETON:
            raise InvalidRegistrationError("A SingletonProvider requires Scope.SINGLETON.")
        overrides = {**current.overrides, key: _Registration(provider, scope)}
        view = _View(self._base.base, overrides, current)
        token = self._overlay.set(view)
        self._layers += 1
        try:
            yield
        finally:
            view.state.closed = True
            self._overlay.reset(token)
            self._layers -= 1

    def reset_overrides(
        self,
        dependency_type: Annotated[
            type[Any] | None, Doc("Clear this type, or all overrides if omitted.")
        ] = None,
        *,
        name: Annotated[str | None, Doc("Trusted optional qualifier.")] = None,
    ) -> None:
        """Reset overrides only in the calling context."""
        remaining = self._view.overrides.copy()
        if dependency_type is None:
            remaining.clear()
        else:
            remaining.pop(_make_key(dependency_type, name), None)
        self._overlay.set(_View(self._base.base, remaining, self._base) if remaining else None)

    @staticmethod
    def _override_provider(
        dependency_type: type[T], replacement: Provider[T] | Factory[T] | T
    ) -> Provider[T]:
        """Adapt a trusted override instance, provider, or factory to the provider protocol."""
        if isinstance(replacement, Provider):
            return replacement
        try:
            is_instance = isinstance(replacement, dependency_type)
        except TypeError as error:
            raise InvalidRegistrationError("Dependency key is not runtime-checkable.") from error
        if is_instance:
            return ObjectProvider(cast(T, replacement))
        if callable(replacement):
            return cast(Provider[T], _as_provider(replacement))
        raise DependencyTypeError(f"Expected an instance of {dependency_type.__name__}.")

    def clear(self) -> None:
        """Remove registrations while retaining ownership of resources until shutdown."""
        self._idle()
        self._base.base.clear()
        self._base.nodes.clear()
        self._base.state.values.clear()
        self._base.state.locks.clear()
        self._generation += 1

    def _keys(self) -> dict[DependencyKey, _Registration]:
        """List effective registrations in stable declaration order."""
        return self._base.base | self._view.overrides

    def validate(self) -> None:
        """Raise the first graph error without initializing providers."""
        for key in self._keys():
            self._view.compile(key)

    def traverse(
        self,
    ) -> Annotated[tuple[DependencyKey, ...], Doc("Unique keys in depth-first order.")]:
        """Walk every effective graph, including disconnected roots."""
        ordered: dict[DependencyKey, None] = {}
        pending = list(reversed(list(self._keys())))
        while pending:
            key = pending.pop()
            if key not in ordered:
                ordered[key] = None
                pending.extend(
                    edge.node.key for edge in reversed(self._view.compile(key).dependencies)
                )
        return tuple(ordered)
