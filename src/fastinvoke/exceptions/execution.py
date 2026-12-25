"""Execution and concurrency failure categories."""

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
