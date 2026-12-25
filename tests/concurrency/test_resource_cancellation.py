"""Concurrency and cancellation contracts for dependency resolution."""

from collections.abc import AsyncIterator
from typing import Annotated

import anyio
import anyio.lowlevel
import pytest

from fastinvoke.dependencies import DependencyContainer, Depends, ResourceProvider, Scope
from fastinvoke.exceptions import LifecycleError

pytestmark = pytest.mark.anyio


async def test_parallel_siblings() -> None:
    """Independent factories must rendezvous before their parent runs."""
    first, second = anyio.Event(), anyio.Event()
    c = DependencyContainer()

    async def left() -> int:
        """Wait for the other branch to start."""
        first.set()
        await second.wait()
        return 2

    async def right() -> str:
        """Reject graph mutation while resolving."""
        second.set()
        await first.wait()
        with pytest.raises(LifecycleError):
            c.clear()
        return "ok"

    def combine(a: Annotated[int, Depends()], b: Annotated[str, Depends()]) -> bytes:
        """Join successful child values."""
        return b.encode() * a

    c.register_factory(int, left)
    c.register_factory(str, right)
    c.register_factory(bytes, combine)
    with anyio.fail_after(2):
        assert await c.resolve(bytes) == b"okok"


async def test_cancel_retry_and_cleanup() -> None:
    """Do not cache cancellation or interrupt asynchronous finalization."""
    calls = 0
    released = anyio.Event()

    async def resource() -> AsyncIterator[int]:
        """Cancel the first acquisition and checkpoint during release."""
        nonlocal calls
        calls += 1
        if calls == 1:
            await anyio.sleep_forever()
        try:
            yield calls
        finally:
            await anyio.lowlevel.checkpoint()
            released.set()

    c = DependencyContainer()
    c.register(int, ResourceProvider(resource), scope=Scope.INVOCATION)
    with anyio.CancelScope() as cancel:
        async with c.invocation():
            with anyio.move_on_after(0.02) as timeout:
                await c.resolve(int)
            assert timeout.cancel_called
            assert await c.resolve(int) == 2
            cancel.cancel()
            await anyio.lowlevel.checkpoint()
    assert released.is_set()
