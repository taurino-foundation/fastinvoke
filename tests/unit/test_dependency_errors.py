"""Boundary checks and failure recovery for standalone dependency graphs."""

from threading import get_ident
from typing import Annotated, Any, Protocol

import pytest

from fastinvoke.dependencies import (
    DependencyContainer,
    DependencyResolver,
    Depends,
    FactoryProvider,
    ResourceProvider,
    Scope,
    SelectorProvider,
    SingletonProvider,
)
from fastinvoke.exceptions import (
    DependencyCycleError,
    DependencyNotFoundError,
    DependencyTypeError,
    InvalidRegistrationError,
    LifecycleError,
    ProviderInitializationError,
)

pytestmark = pytest.mark.anyio


class NonRuntime(Protocol):
    """An invalid isinstance target."""


async def test_invalid_registrations() -> None:
    """Invalid declarations fail before they can poison the graph."""
    c = DependencyContainer()
    bad: Any = 42
    with pytest.raises(InvalidRegistrationError):
        c.register(bad, str)
    with pytest.raises(InvalidRegistrationError):
        c.register(str, str, name=bad)
    with pytest.raises(InvalidRegistrationError):
        c.register(str, str, scope=bad)
    with pytest.raises(InvalidRegistrationError):
        c.register(str, bad)
    with pytest.raises(InvalidRegistrationError):
        FactoryProvider(bad)
    with pytest.raises(InvalidRegistrationError):
        c.register(str, SingletonProvider(str))
    protocol: Any = NonRuntime
    with pytest.raises(InvalidRegistrationError):
        c.register_singleton(protocol, 42)
    c.register(str, str)
    with pytest.raises(InvalidRegistrationError), c.override(protocol, 42):
        pytest.fail("Unsafe key accepted")
    with pytest.raises(DependencyTypeError), c.override(str, bad):
        pytest.fail("Invalid override accepted")
    with pytest.raises(InvalidRegistrationError), c.override(str, SingletonProvider(str)):
        pytest.fail("Invalid lifetime accepted")
    c.clear()
    assert c.describe() == []


async def test_invalid_parameters() -> None:
    """Reject unsafe keyword bindings, malformed hints, and ambiguous annotations."""

    def positional(a: Annotated[int, Depends()], /) -> str:
        """Reject a positional-only dependency."""
        return str(a)

    def duplicated(a: Annotated[int, Depends(), Depends()]) -> str:
        """Reject two explicit markers."""
        return str(a)

    def default(a: Annotated[int, Depends()] = 3) -> str:
        """Reject competing parameter sources."""
        return str(a)

    def generic(a: Annotated[list[int], Depends()]) -> str:
        """Reject a non-runtime key."""
        return str(a)

    def malformed(a: int) -> str:
        """Supply unresolved annotations from a plugin."""
        return str(a)

    malformed.__annotations__ = {"a": "MissingName"}
    c = DependencyContainer()
    for factory in (positional, duplicated, default, generic, malformed):
        c.register(str, factory)
        with pytest.raises(InvalidRegistrationError):
            c.validate()
    c.register(str, str)
    assert await c.resolve(str) == ""


async def test_dynamic_cycle() -> None:
    """Reject recursion from a provider rather than waiting on its own lock."""
    c = DependencyContainer()

    async def recursive() -> int:
        """Re-enter resolution without a declared edge."""
        return await c.resolve(int)

    c.register_factory(int, recursive)
    with pytest.raises(DependencyCycleError):
        await c.resolve(int)


async def test_selector_and_custom_provider() -> None:
    """Preserve typed failures and wrap arbitrary extension exceptions."""

    class Broken:
        """Expose an external failure through the extension protocol."""

        async def provide(self) -> int:
            """Fail without exposing a backend message."""
            raise OSError("private")

    async def choose() -> str:
        """Choose an unregistered branch asynchronously."""
        return "missing"

    def fail() -> str:
        """Simulate a configuration read failure."""
        raise OSError

    def typed() -> str:
        """Propagate a library exception unchanged."""
        raise LifecycleError("closed")

    c = DependencyContainer()
    c.register(int, Broken())
    with pytest.raises(ProviderInitializationError) as info:
        await c.resolve(int)
    assert isinstance(info.value.__cause__, OSError)
    with pytest.raises(DependencyNotFoundError):
        await SelectorProvider(choose, {"ok": int}).provide()
    with pytest.raises(ProviderInitializationError):
        await SelectorProvider(fail, {"ok": int}).provide()
    with pytest.raises(LifecycleError):
        await SelectorProvider(typed, {"ok": int}).provide()
    with pytest.raises(LifecycleError):
        await SingletonProvider(typed).provide()
    with pytest.raises(LifecycleError):
        await ResourceProvider(int).provide()


async def test_thread_and_standalone_reset() -> None:
    """Run blocking factories off loop and preserve standalone provider reset."""
    provider = SingletonProvider(FactoryProvider(lambda: get_ident(), threaded=True))
    assert await provider.provide() != get_ident()
    assert provider.initialized
    provider.reset()
    assert not provider.initialized
    assert await provider.provide() != get_ident()


async def test_diagnostics_and_reset() -> None:
    """Report missing edges and reuse one node for repeated arguments."""

    def pair(a: Annotated[int, Depends()], b: Annotated[int, Depends()], *extra: int) -> str:
        """Inject both parameters from the same registration."""
        return str(a + b)

    c = DependencyContainer()
    c.register(str, pair)
    assert c.describe()[0]["path"] == ["str", "int"]
    c.register(int, lambda: 3, scope=Scope.SINGLETON)
    c.validate()
    assert len(DependencyResolver(c).compile(str).traverse()) == 2
    with c.override(int, FactoryProvider(lambda: 8)):
        assert await c.resolve(str) == "16"
        c.reset_overrides()
        assert await c.resolve(str) == "6"


async def test_sibling_failure() -> None:
    """Unwrap a single task failure without dropping its Python cause."""

    def broken() -> str:
        """Simulate an unreachable dependency."""
        raise OSError

    def root(a: Annotated[str, Depends()], b: Annotated[int, Depends()]) -> bytes:
        """Build a value from independent providers."""
        return a.encode() * b

    c = DependencyContainer()
    c.register(str, broken)
    c.register(int, lambda: 1)
    c.register(bytes, root)
    with pytest.raises(ProviderInitializationError) as info:
        await c.resolve(bytes)
    assert isinstance(info.value.__cause__, OSError)
