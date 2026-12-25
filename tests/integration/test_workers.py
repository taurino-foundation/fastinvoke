"""Use actual spawned workers rather than executor doubles."""

import asyncio
import multiprocessing as mp
import os
import threading

import anyio
import anyio.lowlevel
import pytest

from fastinvoke.exceptions import (
    InvalidRegistrationError,
    SerializationError,
    WorkerExecutionError,
    WorkerInitializationError,
    WorkerUnavailableError,
)
from fastinvoke.execution import ExecutionEngine, ExecutionMode

PROCESS = ExecutionMode.PROCESS
_state: list[int] = []


def _init(value: int) -> None:
    """Create process-local state once."""
    _state.append(value)


def _cpu(n: int) -> tuple[int, int, list[int]]:
    """Compute a sum in the worker and report its identity."""
    return os.getpid(), sum(x * x for x in range(n)), _state


async def _async() -> int:
    """Use a worker-local loop."""
    await anyio.lowlevel.checkpoint()
    return os.getpid()


def _bad() -> None:
    """Raise a deliberately unpicklable error."""
    raise ValueError("secret", threading.Lock())


def _crash() -> None:
    """Simulate a worker lost without cleanup."""
    os._exit(5)


@pytest.mark.parametrize("method", [m for m in mp.get_all_start_methods() if m != "fork"])
@pytest.mark.asyncio
async def test_worker_lifetime(method: str) -> None:
    """Verify isolation, reuse, initializer state and pool shutdown."""
    engine = ExecutionEngine(
        max_workers=1,
        mp_context=mp.get_context(method),
        initializer=_init,
        initargs=(9,),
        worker_backend="asyncio",
    )
    try:
        pid, total, state = await engine.run(_cpu, {"n": 4}, PROCESS)
        assert pid != os.getpid() and total == 14 and state == [9] and not _state
        assert await engine.run(_async, {}, PROCESS) == pid
        assert (await engine.run(_cpu, {"n": 2}, PROCESS))[2] == [9]
    finally:
        await engine.aclose()
    assert pid not in {child.pid for child in mp.active_children()}


@pytest.mark.asyncio
async def test_boundary() -> None:
    """Invalid data and opaque errors must not poison the pool."""
    engine = ExecutionEngine(max_workers=1)
    try:
        with pytest.raises(InvalidRegistrationError):
            await engine.run(_async, {}, PROCESS)
        with pytest.raises(SerializationError):
            await engine.run(_cpu, {"n": threading.Lock()}, PROCESS)
        with pytest.raises(SerializationError):
            await engine.run(threading.Lock, {}, PROCESS)
        with pytest.raises(WorkerExecutionError) as error:
            await engine.run(_bad, {}, PROCESS)
        assert "secret" not in str(error.value) and "ValueError" in str(error.value.details)
        assert await engine.run(os.getpid, {}, PROCESS) != os.getpid()
        with pytest.raises(WorkerUnavailableError):
            await engine.run(_crash, {}, PROCESS)
    finally:
        await engine.aclose()


@pytest.mark.asyncio
async def test_bootstrap_failure() -> None:
    """Initializer failures are distinct from lost workers."""
    engine = ExecutionEngine(initializer=_bad)
    try:
        with pytest.raises(WorkerInitializationError):
            await engine.run(os.getpid, {}, PROCESS)
    finally:
        await engine.aclose()


@pytest.mark.asyncio
async def test_cancel_process() -> None:
    """Cancelling an await never cancels shutdown or leaks a child."""
    engine = ExecutionEngine(max_workers=1, worker_backend="asyncio")
    pid = await engine.run(os.getpid, {}, PROCESS)
    try:
        task = asyncio.create_task(engine.run(anyio.sleep, {"delay": 0.3}, PROCESS))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await engine.aclose()
    assert pid not in {child.pid for child in mp.active_children()}


def _command_failure() -> None:
    """Only expose an intentional public message, not opaque details."""
    from fastinvoke.exceptions import CommandErrorCode, CommandException

    raise CommandException(CommandErrorCode.INVALID_PARAMS, "Invalid count.", threading.Lock())


@pytest.mark.asyncio
async def test_borrowed_pool() -> None:
    """Check command errors and pool ownership across the real worker boundary."""
    from concurrent.futures import ProcessPoolExecutor

    from fastinvoke.exceptions import CommandErrorCode, CommandException, ConfigurationError

    with ProcessPoolExecutor(1, mp_context=mp.get_context("spawn")) as pool:
        with pytest.raises(ConfigurationError):
            ExecutionEngine(process_executor=pool, initializer=_bad)
        engine = ExecutionEngine(process_executor=pool)
        try:
            with pytest.raises(CommandException, match="Invalid count") as caught:
                await engine.run(_command_failure, {}, PROCESS)
            assert (
                caught.value.code == CommandErrorCode.INVALID_PARAMS
                and caught.value.details is None
            )
        finally:
            await engine.aclose()
        assert pool.submit(os.getpid).result() != os.getpid()
