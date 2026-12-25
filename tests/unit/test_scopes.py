"""Tests for dependency lifetime behavior and invocation isolation."""

from __future__ import annotations

import pytest

from fastinvoke.dependencies import DependencyContainer, Scope
from fastinvoke.exceptions import DependencyNotFoundError, LifecycleError


@pytest.mark.asyncio
async def test_scope_exposes_the_three_supported_lifetimes() -> None:
    """Provide named lifetime values for registration without global state."""
    assert {scope.value for scope in Scope} == {"singleton", "invocation", "transient"}


@pytest.mark.asyncio
async def test_register_factory_retains_singleton_semantics() -> None:
    """Keep the legacy factory-registration API lazy and cached."""
    calls = 0

    def create() -> object:
        nonlocal calls
        calls += 1
        return object()

    container = DependencyContainer()
    container.register_factory(object, create)
    assert calls == 0
    first = await container.resolve(object)
    second = await container.resolve(object)
    assert first is second
    assert calls == 1


@pytest.mark.asyncio
async def test_singleton_registration_accepts_none() -> None:
    """Distinguish a cached None value from an absent provider."""
    container = DependencyContainer()
    container.register_singleton(type(None), None)
    assert await container.resolve(type(None)) is None


@pytest.mark.asyncio
async def test_register_defaults_to_transient_scope() -> None:
    """Produce a fresh value for each unscoped register() resolution."""
    container = DependencyContainer()
    container.register(object, object)
    assert await container.resolve(object) is not await container.resolve(object)


@pytest.mark.asyncio
async def test_invocation_scope_caches_only_inside_its_context() -> None:
    """Reuse an invocation value within one context and isolate the next call."""
    container = DependencyContainer()
    container.register(object, object, scope=Scope.INVOCATION)
    with pytest.raises(LifecycleError):
        await container.resolve(object)
    async with container.invocation():
        first = await container.resolve(object)
        assert await container.resolve(object) is first
    async with container.invocation():
        assert await container.resolve(object) is not first


@pytest.mark.asyncio
async def test_transient_scope_is_not_cached_across_invocations() -> None:
    """Keep transient providers fresh even when an invocation context is active."""
    container = DependencyContainer()
    container.register(object, object, scope=Scope.TRANSIENT)
    async with container.invocation():
        assert await container.resolve(object) is not await container.resolve(object)


@pytest.mark.asyncio
async def test_replacing_a_registration_invalidates_its_singleton() -> None:
    """Use the new provider on later resolutions after registration replacement."""
    container = DependencyContainer()
    container.register_factory(str, lambda: "old")
    assert await container.resolve(str) == "old"
    container.register_factory(str, lambda: "new")
    assert await container.resolve(str) == "new"


@pytest.mark.asyncio
async def test_missing_registration_is_a_typed_dependency_error() -> None:
    """Report missing exact keys through the shared exception hierarchy."""
    with pytest.raises(DependencyNotFoundError):
        await DependencyContainer().resolve(str)
