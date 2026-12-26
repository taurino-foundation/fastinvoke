"""Schedule bounded work on the host loop, in threads or in processes.

ExecutionEngine validates the selected policy and resolves AUTO to ASYNC or THREAD.
Per-mode semaphores reject excess outstanding work without waiting. Async handlers and
custom strategies also use AnyIO capacity limiters. Submitted executor jobs retain
admission until completion, even if the caller stops waiting.

An AnyIO deadline covers dispatch. Cancellation signals a cooperative thread through a
context-local event read by cancellation_requested. With join_thread enabled, the host
waits for a running thread before releasing its arguments. A timeout does not forcibly
stop running worker code.

The engine creates its own process pool lazily and uses the private worker codec for
process calls. Shutdown joins owned executors but leaves borrowed pools to their caller.
aclose offloads the blocking shutdown under a cancellation shield.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import inspect
import math
import multiprocessing as mp
from collections.abc import Callable, Mapping
from concurrent.futures import BrokenExecutor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from contextvars import ContextVar, copy_context
from functools import partial
from multiprocessing.context import BaseContext
from threading import BoundedSemaphore, Event, Lock
from typing import Annotated, Any

import anyio
from annotated_doc import Doc

from ..exceptions import (
    CapacityExceededError,
    ConfigurationError,
    ExecutionTimeoutError,
    ExecutorUnavailableError,
    InvalidRegistrationError,
    WorkerUnavailableError,
)
from ._policy import ExecutionMode, ExecutionStrategy, _is_async, validate_execution
from ._worker import _decode, _encode, _execute, _initialize

_stop: ContextVar[Event | None] = ContextVar("fastinvoke_stop", default=None)


def cancellation_requested() -> Annotated[
    bool, Doc("Whether the host stopped waiting for this thread.")
]:
    """Poll in a blocking handler between units of work; not a process signal."""
    flag = _stop.get()
    return flag is not None and flag.is_set()


class ExecutionEngine:
    """Schedule handlers on one host backend; close after draining host invocations.

    Thread and process jobs retain capacity even when their caller is cancelled.
    Caller-supplied executors and strategies remain owned by the application.
    """

    def __init__(
        self,
        *,
        max_workers: Annotated[int, Doc("Concurrent calls per owned pool or strategy.")] = 4,
        max_queue: Annotated[int, Doc("Extra outstanding jobs allowed per mode.")] = 64,
        timeout: Annotated[float | None, Doc("Deadline in seconds including queue time.")] = None,
        mp_context: Annotated[
            BaseContext | None, Doc("Explicit multiprocessing context; defaults to spawn.")
        ] = None,
        initializer: Annotated[
            Callable[..., None] | None, Doc("Synchronous worker bootstrap.")
        ] = None,
        initargs: Annotated[tuple[Any, ...], Doc("Arguments passed to the worker bootstrap.")] = (),
        worker_backend: Annotated[
            str | None, Doc("Enable async workers on asyncio or trio.")
        ] = None,
        thread_executor: Annotated[
            ThreadPoolExecutor | None, Doc("Borrowed host thread pool.")
        ] = None,
        process_executor: Annotated[
            ProcessPoolExecutor | None, Doc("Borrowed host process pool.")
        ] = None,
        strategies: Annotated[
            Mapping[ExecutionMode, ExecutionStrategy] | None,
            Doc("Host scheduling overrides keyed by concrete mode."),
        ] = None,
    ) -> None:
        """Validate settings without creating processes or changing global policy."""
        if (
            type(max_workers) is not int
            or max_workers < 1
            or type(max_queue) is not int
            or max_queue < 0
        ):
            raise ConfigurationError("Expected positive max_workers and nonnegative max_queue.")
        if timeout is not None and (
            type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0
        ):
            raise ConfigurationError("Timeout must be finite and positive.")
        if worker_backend not in (None, "asyncio", "trio"):
            raise ConfigurationError("Expected asyncio or trio as worker_backend.")
        if process_executor and (mp_context or initializer or initargs):
            raise ConfigurationError("Configure context and bootstrap on the borrowed pool.")
        if (initargs and not initializer) or (initializer and _is_async(initializer)):
            raise ConfigurationError("Provide a synchronous worker initializer.")
        if strategies and ExecutionMode.AUTO in strategies:
            raise ConfigurationError("Override concrete modes rather than AUTO.")
        self._workers = max_workers
        self._timeout = timeout
        self._context = mp_context or mp.get_context("spawn")
        self._initializer = initializer
        self._args = initargs
        self._backend = worker_backend
        self._threads = thread_executor or ThreadPoolExecutor(max_workers)
        self._processes = process_executor
        self._own_threads = thread_executor is None
        self._own_processes = process_executor is None
        self._strategies = dict(strategies or {})
        self._slots = {mode: BoundedSemaphore(max_workers + max_queue) for mode in ExecutionMode}
        self._limits: dict[ExecutionMode, anyio.CapacityLimiter] = {}
        self._lock = Lock()
        self._closed = False

    def _submit_process(self, func: Callable[..., Any], kwargs: dict[str, Any]) -> Future[Any]:
        """Serialize and spawn off-loop; serialize pool creation against shutdown."""
        payload = _encode(func, kwargs)
        with self._lock:
            if self._closed:
                raise ExecutorUnavailableError("Execution engine is closed.")
            if self._processes is None:
                self._processes = ProcessPoolExecutor(
                    self._workers,
                    mp_context=self._context,
                    initializer=_initialize,
                    initargs=(self._initializer, self._args),
                )
            return self._processes.submit(_execute, payload, self._backend)

    async def run(
        self,
        func: Annotated[Callable[..., Any], Doc("Registered callable.")],
        kwargs: Annotated[dict[str, Any], Doc("Resolved keyword arguments.")],
        mode: Annotated[ExecutionMode, Doc("Trusted registration policy.")],
        *,
        join_thread: Annotated[
            bool, Doc("Wait for a cancelled thread before releasing resources.")
        ] = False,
    ) -> Annotated[Any, Doc("Handler result before transport encoding.")]:
        """Reject overload immediately; external cancellation is not a deadline."""
        if self._closed:
            raise ExecutorUnavailableError("Execution engine is closed.")
        validate_execution(func, mode)
        if mode is ExecutionMode.AUTO:
            mode = ExecutionMode.ASYNC if _is_async(func) else ExecutionMode.THREAD
        with anyio.move_on_after(self._timeout) as scope:
            value = await self._dispatch(func, kwargs, mode, join_thread)
            if not scope.cancel_called:
                return value
        raise ExecutionTimeoutError("Execution deadline exceeded.")

    async def _dispatch(
        self,
        func: Callable[..., Any],
        kwargs: dict[str, Any],
        mode: ExecutionMode,
        join_thread: bool,
    ) -> Any:
        """Transfer admission to submitted jobs so abandonment cannot grow the queue."""
        slot = self._slots[mode]
        if not slot.acquire(blocking=False):
            raise CapacityExceededError("Execution queue is full.")
        # A native task may be cancelled during the off-loop spawn itself. Transfer
        # the slot atomically to the submitter before touching the process pool.
        ticket: Future[None] = Future()
        stop = Event()

        def submit() -> Future[Any]:
            """Retain admission until completion, including after host cancellation."""
            if not ticket.set_running_or_notify_cancel():
                raise ExecutorUnavailableError("Submission was cancelled.")
            job = None
            try:
                if mode is ExecutionMode.THREAD:
                    context = copy_context()
                    context.run(_stop.set, stop)
                    job = self._threads.submit(context.run, partial(func, **kwargs))
                else:
                    job = self._submit_process(func, kwargs)
                job.add_done_callback(lambda _: slot.release())
                if stop.is_set():
                    job.cancel()
                return job
            finally:
                if job is None:
                    slot.release()

        try:
            strategy = self._strategies.get(mode)
            if strategy is not None or mode is ExecutionMode.ASYNC:
                if mode not in self._limits:
                    self._limits[mode] = anyio.CapacityLimiter(self._workers)
                async with self._limits[mode]:
                    if strategy is not None:
                        return await strategy.run(func, kwargs)
                    return await func(**kwargs)
            if mode is ExecutionMode.PROCESS and _is_async(func) and self._backend is None:
                raise InvalidRegistrationError("Async process handlers require worker_backend.")
            try:
                if mode is ExecutionMode.THREAD:
                    job = submit()
                else:
                    job = await anyio.to_thread.run_sync(submit, abandon_on_cancel=True)
            except (BrokenExecutor, RuntimeError, OSError) as exc:
                raise WorkerUnavailableError("Worker pool is unavailable.") from exc
            try:
                # A Future may contain a coroutine, which Trio rejects as a worker return value.
                await anyio.to_thread.run_sync(job.exception, abandon_on_cancel=True)
                result = job.result()
            except anyio.get_cancelled_exc_class():
                stop.set()
                if join_thread and mode is ExecutionMode.THREAD and not job.cancel():
                    with anyio.CancelScope(shield=True):
                        await anyio.to_thread.run_sync(job.exception)
                        if job.exception() is None:
                            pending = job.result()
                            if inspect.iscoroutine(pending):
                                pending.close()
                raise
            except BrokenExecutor as exc:
                raise WorkerUnavailableError("Worker pool failed.") from exc
            finally:
                job.cancel()
            if mode is ExecutionMode.PROCESS:
                return await anyio.to_thread.run_sync(_decode, result)
            return await result if inspect.isawaitable(result) else result
        finally:
            stop.set()
            if ticket.cancel():
                slot.release()

    def close(self) -> Annotated[None, Doc("Return after owned executors have stopped.")]:
        """Block until jobs finish; call outside worker and event-loop threads."""
        with self._lock:
            self._closed = True
            if self._own_threads:
                self._threads.shutdown()
            if self._own_processes and self._processes:
                self._processes.shutdown()

    async def aclose(self) -> Annotated[None, Doc("Return after joining owned workers.")]:
        """Join off-loop under a shield against host cancellation scopes."""
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(self.close)
