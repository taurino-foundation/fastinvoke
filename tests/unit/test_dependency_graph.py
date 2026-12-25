"""Direct resolution and effective graph diagnostics."""

from typing import Annotated

import pytest

from fastinvoke.dependencies import DependencyContainer, DependencyResolver, Depends, Scope
from fastinvoke.exceptions import DependencyNotFoundError, ScopeViolationError

pytestmark = pytest.mark.anyio


def label(value: Annotated[str, Depends("primary")]) -> bytes:
    """Capture the named value in a cached parent."""
    return value.encode()


async def test_parent_cache_isolation() -> None:
    """Rebuild affected ancestors only, without poisoning base or nested contexts."""
    c = DependencyContainer()
    c.register_factory(bytes, label)
    with pytest.raises(DependencyNotFoundError, match=r"bytes.*str"):
        c.validate()
    c.register_singleton(str, "private", name="primary")
    c.register_factory(object, object)
    original = await c.resolve(bytes)
    unrelated = await c.resolve(object)
    graph = DependencyResolver(c).compile(bytes)
    assert c.traverse()[:2] == graph.traverse()
    assert "private" not in repr(c.describe())
    with c.override(str, lambda: "outer", name="primary"):
        outer = await graph.resolve()
        assert outer == b"outer"
        assert await c.resolve(object) is unrelated
        with c.override(str, "inner", name="primary"):
            assert await c.resolve(bytes) == b"inner"
            c.reset_overrides(str, name="primary")
            assert await c.resolve(bytes) is original
        assert await c.resolve(bytes) is outer
    assert await c.resolve(bytes) is original
    c.register_singleton(str, "changed", name="primary")
    assert await c.resolve(bytes) == b"changed"
    assert await c.resolve(object) is unrelated


async def test_direct_captive() -> None:
    """Direct calls enforce the same lifetime constraints as compiled graphs."""
    c = DependencyContainer()
    c.register(str, lambda: "invocation", name="primary", scope=Scope.INVOCATION)
    c.register_factory(bytes, label)
    with pytest.raises(ScopeViolationError):
        await c.resolve(bytes)


async def test_shared_provider_wrappers() -> None:
    """Built-in singleton wrappers cannot leak custom values across containers."""
    from fastinvoke.dependencies import SingletonProvider

    class Custom:
        """Supply a fresh value whenever an owner requests one."""

        async def provide(self) -> object:
            """Do not cache at provider level."""
            return object()

    shared = SingletonProvider(Custom())
    first, second = DependencyContainer(), DependencyContainer()
    for c in (first, second):
        c.register(object, shared, scope=Scope.SINGLETON)
    assert await first.resolve(object) is not await second.resolve(object)
