"""Adapt objects, factories and managed resources to the provider protocol.

Provider is a runtime-checkable structural protocol with an async provide method.
ObjectProvider returns an existing value. FactoryProvider calls a factory with optional
resolved keywords, supports explicit thread offload and awaits awaitable results.
SelectorProvider chooses among configured sources at resolution time.

A standalone SingletonProvider uses an unset sentinel and a lazily created AnyIO lock to
cache a successful result, including None. Container-managed caching instead follows the
registered scope. ResourceProvider describes a factory for the lifecycle manager and
rejects direct provision because no owner would be available to close it.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping
from functools import partial
from typing import Annotated, Any, Generic, Protocol, TypeVar, Union, runtime_checkable

import anyio
from annotated_doc import Doc

from ..exceptions import (
    DependencyNotFoundError,
    FastInvokeError,
    InvalidRegistrationError,
    ProviderInitializationError,
)

T = TypeVar("T")
T_co = TypeVar("T_co", covariant=True)
Factory = Callable[..., Union[T, Awaitable[T]]]
_UNSET = object()


@runtime_checkable
class Provider(Protocol[T_co]):
    """Describe an async provider that returns one typed dependency value."""

    async def provide(self) -> Annotated[T_co, Doc("Resolve and return this provider's value.")]:
        """Resolve a single value according to the provider's own contract."""
        ...


async def _run_factory(
    factory: Factory[T], kwargs: Mapping[str, Any] | None = None, *, threaded: bool = False
) -> T:
    """Call a sync or async factory with compiled keyword arguments if supplied."""
    try:
        call = partial(factory, **(kwargs or {}))
        result = await anyio.to_thread.run_sync(call) if threaded else call()
        if inspect.isawaitable(result):
            return await result
        return result
    except FastInvokeError:
        raise
    except Exception as error:
        raise ProviderInitializationError(
            "Dependency provider initialization failed.",
            details={"exception_type": type(error).__name__},
        ) from error


async def _run_provider(provider: Provider[T]) -> T:
    """Call an extension provider while preserving control-flow exceptions."""
    try:
        return await provider.provide()
    except FastInvokeError:
        raise
    except Exception as error:
        raise ProviderInitializationError(
            "Dependency provider initialization failed.",
            details={"exception_type": type(error).__name__},
        ) from error


def _as_provider(source: Provider[T] | Factory[T]) -> Provider[T]:
    """Adapt a callable factory into the common provider protocol."""
    if isinstance(source, Provider):
        return source
    if callable(source):
        return FactoryProvider(source)
    raise InvalidRegistrationError("A provider must be a Provider or callable factory.")


class ObjectProvider(Generic[T]):
    """Return a fixed object without copying or invoking it."""

    def __init__(
        self, value: Annotated[T, Doc("The exact object returned for every call.")]
    ) -> None:
        """Store the supplied object as an immutable provider source."""
        self._value = value

    async def provide(self) -> Annotated[T, Doc("The value supplied by this provider.")]:
        """Return the exact registered object, including a valid None value."""
        return self._value


class FactoryProvider(Generic[T]):
    """Lazily call a sync or async factory on every provider request."""

    def __init__(
        self,
        factory: Annotated[
            Factory[T], Doc("Sync or async factory with optional Depends parameters.")
        ],
        *,
        threaded: Annotated[
            bool, Doc("Run a blocking sync factory on an AnyIO worker thread.")
        ] = False,
    ) -> None:
        """Store a callable without running it during registration."""
        if not callable(factory) or (threaded and inspect.iscoroutinefunction(factory)):
            raise InvalidRegistrationError("Thread offload requires a synchronous callable.")
        self._factory = factory
        self._threaded = threaded

    @property
    def factory(self) -> Annotated[Factory[T], Doc("The original factory.")]:
        """Expose the trusted callable for one-time signature compilation."""
        return self._factory

    async def provide(self) -> Annotated[T, Doc("The value supplied by this provider.")]:
        """Create one value and await it only when the factory returns an awaitable."""
        return await _run_factory(self._factory, threaded=self._threaded)

    async def provide_with(
        self, **kwargs: Annotated[Any, Doc("Resolved parameter values.")]
    ) -> Annotated[T, Doc("The constructed value.")]:
        """Create one value using kwargs compiled from explicit Depends markers."""
        return await _run_factory(self._factory, kwargs, threaded=self._threaded)


class SingletonProvider(Generic[T]):
    """Lazily cache one factory/provider value behind a per-provider async lock."""

    def __init__(
        self,
        source: Annotated[
            Provider[T] | Factory[T],
            Doc("A provider or factory whose first resolved value is cached."),
        ],
    ) -> None:
        """Wrap a source provider while leaving initialization deferred."""
        self._source = _as_provider(source)
        self._value: object = _UNSET
        self._lock: anyio.Lock | None = None

    @property
    def source(self) -> Annotated[Provider[T], Doc("Wrapped provider.")]:
        """Expose the wrapped provider for trusted compile-time introspection."""
        return self._source

    @property
    def initialized(self) -> Annotated[bool, Doc("Whether the standalone cache is populated.")]:
        """Report whether this provider has successfully cached its first value."""
        return self._value is not _UNSET

    def reset(self) -> None:
        """Invalidate the cached value; call only when no resolution is active."""
        self._value = _UNSET

    async def provide(self) -> Annotated[T, Doc("The value supplied by this provider.")]:
        """Initialize once per provider instance and safely cache even None."""
        if self._value is not _UNSET:
            return self._value  # type: ignore[return-value]
        if self._lock is None:
            self._lock = anyio.Lock()
        async with self._lock:
            if self._value is _UNSET:
                self._value = await _run_provider(self._source)
        return self._value  # type: ignore[return-value]


class ResourceProvider(Generic[T]):
    """Declare a manager or generator whose lifetime belongs to the container."""

    def __init__(
        self,
        source: Annotated[
            Callable[..., Any], Doc("Resource factory returning a manager or generator.")
        ],
    ) -> None:
        """Keep the initializer lazy; the registered scope controls caching."""
        self.source: Annotated[
            FactoryProvider[Any], Doc("Resource initializer for graph compilation.")
        ] = FactoryProvider(source)

    async def provide(self) -> Annotated[T, Doc("Managed values require an owning container.")]:
        """Reject unsafe standalone acquisition without a cleanup owner."""
        from ..exceptions import LifecycleError

        raise LifecycleError("Resolve ResourceProvider through a container.")


class SelectorProvider(Generic[T]):
    """Select one trusted provider from a fixed mapping using Python logic."""

    def __init__(
        self,
        selector: Annotated[
            Callable[[], Any | Awaitable[Any]], Doc("Trusted selector for a choice key.")
        ],
        choices: Annotated[
            Mapping[Any, Provider[T] | Factory[T]], Doc("Allowed selector keys and providers.")
        ],
    ) -> None:
        """Store the selector and adapt all allowed choices once."""
        self._selector = selector
        self._choices = {key: _as_provider(provider) for key, provider in choices.items()}

    async def provide(self) -> Annotated[T, Doc("The value supplied by this provider.")]:
        """Resolve only the provider matching the trusted selector's result."""
        try:
            key = self._selector()
            if inspect.isawaitable(key):
                key = await key
            provider = self._choices[key]
        except KeyError as error:
            raise DependencyNotFoundError("No provider matches the selected dependency.") from error
        except FastInvokeError:
            raise
        except Exception as error:
            raise ProviderInitializationError(
                "Dependency selector failed.",
                details={"exception_type": type(error).__name__},
            ) from error
        return await _run_provider(provider)
