"""Distinguish execution failures from admission and concurrency errors.

ExecutionError covers unavailable executors, expired deadlines and failures during
worker startup, execution or availability. Each subclass provides a distinct default
code while sharing the execution wire name.

CapacityExceededError belongs to the separate ConcurrencyError branch. Code catching
only ExecutionError therefore does not catch an overloaded queue. The scheduler raises
these exceptions; the classes do not terminate jobs, retry submissions or manage worker
pools.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from .base import FastInvokeError


class ExecutionError(FastInvokeError):
    """Base class for failures in an explicitly selected execution strategy."""

    default_code = "EXECUTION_ERROR"
    wire_name = "ExecutionError"


class ExecutorUnavailableError(ExecutionError):
    """Report that a requested executor cannot be used in this environment."""

    default_code = "EXECUTOR_UNAVAILABLE"


class ExecutionTimeoutError(ExecutionError):
    """Report a timeout explicitly owned by the execution strategy."""

    default_code = "EXECUTION_TIMEOUT"


class WorkerInitializationError(ExecutionError):
    """Report failure while initializing an execution worker."""

    default_code = "WORKER_INITIALIZATION_ERROR"


class WorkerExecutionError(ExecutionError):
    """Report a safe remote description of a worker command failure."""

    default_code = "WORKER_EXECUTION_ERROR"


class WorkerUnavailableError(ExecutionError):
    """Report a worker process or thread that stopped accepting work."""

    default_code = "WORKER_UNAVAILABLE"


class ConcurrencyError(FastInvokeError):
    """Base class for bounded-concurrency and capacity failures."""

    default_code = "CONCURRENCY_ERROR"
    wire_name = "ConcurrencyError"


class CapacityExceededError(ConcurrencyError):
    """Report a full configured execution or resolution capacity."""

    default_code = "CAPACITY_EXCEEDED"
