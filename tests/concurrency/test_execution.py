"""Exercise host scheduling, context propagation and cancellation."""

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from typing import Any

import anyio
import anyio.lowlevel
import pytest

from fastinvoke.exceptions import (
    CapacityExceededError,
    ConfigurationError,
    ExecutionTimeoutError,
    ExecutorUnavailableError,
    InvalidRegistrationError,
)
from fastinvoke.execution import ExecutionEngine, validate_execution
from fastinvoke.execution import ExecutionMode as Mode


async def _native() -> int:
    """Report the host thread after yielding."""
    await anyio.lowlevel.checkpoint()
    return threading.get_ident()


@pytest.mark.parametrize("backend", ["asyncio", "trio"])
def test_backends(backend: str) -> None:
    """AUTO must preserve context and keep blocking calls off the host."""
    if backend == "trio":
        pytest.importorskip("trio")

    async def check() -> None:
        """Run on a host-selected loop."""
        var = ContextVar("trace")
        var.set("request")
        engine = ExecutionEngine()
        try:
            assert await engine.run(_native, {}, Mode.AUTO) == threading.get_ident()
            assert await engine.run(threading.get_ident, {}, Mode.AUTO) != threading.get_ident()
            assert await engine.run(var.get, {}, Mode.THREAD) == "request"
        finally:
            await engine.aclose()
        with pytest.raises(ExecutorUnavailableError):
            await engine.run(_native, {}, Mode.AUTO)

    anyio.run(check, backend=backend)


@pytest.mark.asyncio
async def test_backpressure_after_timeout() -> None:
    """An abandoned job must count until the underlying thread exits."""
    release = threading.Event()
    started = threading.Event()

    def block() -> None:
        """Hold the only worker beyond the deadline."""
        started.set()
        release.wait(5)

    engine = ExecutionEngine(max_workers=1, max_queue=0, timeout=0.15)
    try:
        with pytest.raises(ExecutionTimeoutError):
            await engine.run(block, {}, Mode.THREAD)
        assert started.is_set()
        with pytest.raises(CapacityExceededError):
            await engine.run(block, {}, Mode.THREAD)
    finally:
        release.set()
        await engine.aclose()


@pytest.mark.asyncio
async def test_cancellation_and_deadline() -> None:
    """External cancellation and handler timeouts are not engine deadlines."""
    engine = ExecutionEngine(timeout=0.1)
    task = asyncio.create_task(engine.run(anyio.sleep_forever, {}, Mode.ASYNC))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    with pytest.raises(ExecutionTimeoutError):
        await engine.run(anyio.sleep_forever, {}, Mode.ASYNC)

    async def fail() -> None:
        """Simulate a third-party timeout."""
        raise TimeoutError("upstream")

    with pytest.raises(TimeoutError, match="upstream"):
        await engine.run(fail, {}, Mode.AUTO)
    engine.close()


@pytest.mark.asyncio
async def test_strategy_and_borrowed_pool() -> None:
    """Host strategies override scheduling; pool ownership remains external."""

    class Scheduler:
        """Replace native execution with a queue adapter."""

        async def run(self, func: Any, kwargs: dict[str, Any]) -> Any:
            """Return a queue receipt."""
            return func.__name__, kwargs

    with ThreadPoolExecutor(thread_name_prefix="borrowed") as pool:
        engine = ExecutionEngine(thread_executor=pool, strategies={Mode.ASYNC: Scheduler()})
        assert await engine.run(_native, {}, Mode.AUTO) == ("_native", {})
        assert (await engine.run(threading.current_thread, {}, Mode.AUTO)).name.startswith(
            "borrowed"
        )
        await engine.aclose()
        assert pool.submit(int, 3).result() == 3


@pytest.mark.parametrize(
    "options",
    [
        {"max_workers": 0},
        {"max_queue": -1},
        {"timeout": 0},
        {"timeout": float("nan")},
        {"worker_backend": "unknown"},
    ],
)
def test_bad_options(options: dict[str, Any]) -> None:
    """Reject invalid scheduler settings before allocating workers."""
    with pytest.raises(ConfigurationError):
        ExecutionEngine(**options)


def test_registration() -> None:
    """Reject mode mismatches and local process targets early."""
    with pytest.raises(InvalidRegistrationError):
        validate_execution(_native, Mode.THREAD)
    with pytest.raises(InvalidRegistrationError):
        validate_execution(int, Mode.ASYNC)
    with pytest.raises(InvalidRegistrationError):
        validate_execution(lambda: 0, Mode.PROCESS)


@pytest.mark.asyncio
async def test_cooperative_thread_stop() -> None:
    """Cancelling the waiter must signal a running cooperative handler."""
    from fastinvoke.execution import cancellation_requested

    started = threading.Event()
    stopped = threading.Event()

    def work() -> None:
        """Stop between bounded units of work."""
        started.set()
        for _ in range(200):
            if cancellation_requested():
                stopped.set()
                return
            stopped.wait(0.01)

    engine = ExecutionEngine()
    try:
        task = asyncio.create_task(engine.run(work, {}, Mode.AUTO))
        assert await anyio.to_thread.run_sync(started.wait, 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert await anyio.to_thread.run_sync(stopped.wait, 1)
        assert not cancellation_requested()
    finally:
        await engine.aclose()
