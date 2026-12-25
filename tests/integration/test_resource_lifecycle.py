"""Managed dependency lifetime and ownership tests."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated

import pytest

from fastinvoke.dependencies import DependencyContainer, Depends, ResourceProvider, Scope
from fastinvoke.exceptions import LifecycleError, ResourceInitializationError, ResourceShutdownError

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("decorate", [True, False])
async def test_resource_order(decorate: bool) -> None:
    """Enter raw generators or decorated managers and unwind dependents first."""
    log: list[str] = []

    def base() -> Iterator[str]:
        """Keep the shared connection open until its clients close."""
        log.append("open")
        yield "db"
        log.append("closed")

    async def client(db: Annotated[str, Depends()]) -> AsyncIterator[bytes]:
        """Capture the live connection."""
        log.append(db)
        yield db.encode()
        log.append("released")

    async with DependencyContainer() as c:
        c.register(
            str, ResourceProvider(contextmanager(base) if decorate else base), scope=Scope.SINGLETON
        )
        c.register(
            bytes,
            ResourceProvider(asynccontextmanager(client) if decorate else client),
            scope=Scope.SINGLETON,
        )
        assert not log
        await c.init_resources()
        assert log == ["open", "db"]
        assert await c.resolve(bytes) == b"db"
        with pytest.raises(LifecycleError):
            c.close()
    await c.aclose()
    assert log == ["open", "db", "released", "closed"]
    with pytest.raises(LifecycleError):
        await c.resolve(str)


async def test_detached() -> None:
    """Background ownership outlives context reset, not explicit release."""
    log: list[int] = []

    def resource() -> Iterator[int]:
        """Record exactly one finalization."""
        yield 1
        log.append(1)

    c = DependencyContainer()
    c.register(int, ResourceProvider(resource), scope=Scope.INVOCATION)
    async with c.invocation() as scope:
        assert await c.resolve(int) == 1
        scope.detach()
    assert not log
    with pytest.raises(LifecycleError):
        await c.resolve(int)
    with pytest.raises(LifecycleError):
        await c.aclose()
    await scope.aclose()
    await scope.aclose()
    assert log == [1]
    await c.aclose()


async def test_partial_init() -> None:
    """A failed warmup rolls back only newly opened resources."""
    log: list[str] = []

    def good() -> Iterator[str]:
        """Record acquisition and release."""
        log.append("started")
        try:
            yield "ok"
        finally:
            log.append("finished")

    def broken() -> Iterator[int]:
        """Fail before yielding a usable value."""
        raise OSError

    c = DependencyContainer()
    c.register(str, ResourceProvider(good), scope=Scope.SINGLETON)
    c.register(int, ResourceProvider(broken), scope=Scope.SINGLETON)
    with pytest.raises(ResourceInitializationError):
        await c.init_resources()
    assert log == ["started", "finished"]
    assert await c.resolve(str) == "ok"
    c.close()
    c.close()
    assert log == ["started", "finished"] * 2


async def test_cleanup_error() -> None:
    """Keep the original shutdown error as the cause."""

    def broken() -> Iterator[int]:
        """Simulate a failed release."""
        yield 1
        raise OSError

    c = DependencyContainer()
    c.register(int, ResourceProvider(broken))
    await c.resolve(int)
    with pytest.raises(ResourceShutdownError) as info:
        await c.aclose()
    assert isinstance(info.value.__cause__, OSError)


async def test_invalid_resource_and_sync_shutdown() -> None:
    """Reject non-managers and preserve all synchronous cleanup causes."""
    c = DependencyContainer()
    c.register(int, ResourceProvider(lambda: 42))
    with pytest.raises(ResourceInitializationError):
        await c.resolve(int)

    def broken() -> Iterator[int]:
        """Fail on every release."""
        yield 1
        raise OSError

    c.register(int, ResourceProvider(broken))
    await c.resolve(int)
    await c.resolve(int)
    with pytest.raises(ResourceShutdownError) as info:
        c.close()
    assert len(getattr(info.value.__cause__, "exceptions", ())) == 2


async def test_failure_after_detach() -> None:
    """Only a successful exit transfers cleanup; preserve both errors on failure."""

    def broken() -> Iterator[int]:
        """Fail while releasing an acquired invocation resource."""
        try:
            yield 1
        finally:
            raise OSError

    c = DependencyContainer()
    c.register(int, ResourceProvider(broken), scope=Scope.INVOCATION)
    scope = None
    with pytest.raises(Exception, match="Operation and cleanup") as info:
        async with c.invocation() as scope:
            await c.init_resources()
            scope.detach()
            raise ValueError("primary")
    failures = getattr(info.value, "exceptions", ())
    assert len(failures) == 2
    primary, cleanup = failures
    assert isinstance(primary, ValueError)
    assert isinstance(cleanup, ResourceShutdownError)
    assert scope is not None
    with pytest.raises(LifecycleError):
        scope.detach()
    await c.aclose()
