"""Concurrency regression tests for singleton provider ownership."""

from __future__ import annotations

import asyncio

import pytest

from fastinvoke.dependencies import DependencyContainer


@pytest.mark.asyncio
async def test_concurrent_factory_resolution_initializes_one_singleton() -> None:
    """Serialize only concurrent initialization of the same singleton key."""
    calls = 0

    async def create() -> object:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return object()

    container = DependencyContainer()
    container.register_factory(object, create)
    values = await asyncio.gather(*(container.resolve(object) for _ in range(20)))
    assert calls == 1
    assert all(value is values[0] for value in values)


@pytest.mark.asyncio
async def test_cancelled_singleton_initialization_releases_lock_and_retries() -> None:
    """Do not cache cancellation and allow a later caller to initialize anew."""
    attempts = 0
    started = asyncio.Event()
    blocked = asyncio.Event()

    async def create() -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            started.set()
            await blocked.wait()
        return "ready"

    container = DependencyContainer()
    container.register_factory(str, create)
    pending = asyncio.create_task(container.resolve(str))
    await started.wait()
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert await container.resolve(str) == "ready"
    assert attempts == 2
