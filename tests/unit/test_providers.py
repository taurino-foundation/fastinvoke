"""Tests for provider primitives and standalone dependency container behavior."""

from __future__ import annotations

import pytest

from fastinvoke.dependencies import (
    DependencyContainer,
    FactoryProvider,
    ObjectProvider,
    Scope,
    SelectorProvider,
    SingletonProvider,
)
from fastinvoke.exceptions import DependencyTypeError, ProviderInitializationError


@pytest.mark.asyncio
async def test_object_provider_returns_its_original_value() -> None:
    """Keep an explicitly supplied object unchanged across provider calls."""
    value = object()
    provider = ObjectProvider(value)
    assert await provider.provide() is value


@pytest.mark.asyncio
async def test_factory_provider_is_lazy_and_awaits_sync_or_async_factories() -> None:
    """Invoke the factory only on resolution and await an awaitable result."""
    calls = 0

    def sync_factory() -> int:
        nonlocal calls
        calls += 1
        return calls

    provider = FactoryProvider(sync_factory)
    assert calls == 0
    assert await provider.provide() == 1
    assert calls == 1

    async def async_factory() -> str:
        return "async result"

    assert await FactoryProvider(async_factory).provide() == "async result"


@pytest.mark.asyncio
async def test_singleton_provider_caches_even_a_none_value() -> None:
    """Use explicit initialization state so None remains a valid singleton."""
    calls = 0

    def factory() -> None:
        nonlocal calls
        calls += 1
        return None

    provider = SingletonProvider(factory)
    assert await provider.provide() is None
    assert await provider.provide() is None
    assert calls == 1


@pytest.mark.asyncio
async def test_selector_provider_resolves_the_selected_factory() -> None:
    """Choose a provider through trusted Python selector logic."""
    selector = SelectorProvider(
        lambda: "blue",
        {"red": FactoryProvider(lambda: "R"), "blue": FactoryProvider(lambda: "B")},
    )
    assert await selector.provide() == "B"


@pytest.mark.asyncio
async def test_factory_failures_are_chained_as_provider_errors() -> None:
    """Keep the original provider exception as a Python cause."""

    def broken_factory() -> int:
        raise OSError("filesystem detail")

    with pytest.raises(ProviderInitializationError) as raised:
        await FactoryProvider(broken_factory).provide()
    assert isinstance(raised.value.__cause__, OSError)
    assert "filesystem detail" not in str(raised.value)


@pytest.mark.asyncio
async def test_container_does_not_cache_a_factory_value_with_the_wrong_type() -> None:
    """Retry a provider after a type-invalid result instead of poisoning its cache."""
    calls = 0

    def factory() -> object:
        nonlocal calls
        calls += 1
        return 4 if calls == 1 else "valid"

    container = DependencyContainer()
    container.register_factory(str, factory)
    with pytest.raises(DependencyTypeError):
        await container.resolve(str)
    assert await container.resolve(str) == "valid"
    assert calls == 2


@pytest.mark.asyncio
async def test_container_resets_a_singleton_provider_after_type_mismatch() -> None:
    """Clear a built-in provider cache when it held a value of the wrong type."""
    calls = 0

    def factory() -> object:
        nonlocal calls
        calls += 1
        return 4 if calls == 1 else "valid"

    container = DependencyContainer()
    container.register(str, SingletonProvider(factory), scope=Scope.SINGLETON)
    with pytest.raises(DependencyTypeError):
        await container.resolve(str)
    assert await container.resolve(str) == "valid"
    assert calls == 2


@pytest.mark.asyncio
async def test_containers_are_isolated_and_names_are_exact_keys() -> None:
    """Keep same-type named services separate within and across containers."""
    first = DependencyContainer()
    second = DependencyContainer()
    first.register_singleton(str, "primary", name="primary")
    first.register_singleton(str, "replica", name="replica")
    second.register_singleton(str, "other", name="primary")
    assert await first.resolve(str, name="primary") == "primary"
    assert await first.resolve(str, name="replica") == "replica"
    assert await second.resolve(str, name="primary") == "other"
