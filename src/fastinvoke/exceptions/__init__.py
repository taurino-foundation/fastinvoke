"""Public exception re-exports for applications and transport adapters."""

from .base import (
    ConfigurationError,
    DuplicateRegistrationError,
    FastInvokeError,
    InvalidRegistrationError,
    LifecycleError,
    RegistrationError,
    ResourceError,
    ResourceInitializationError,
    ResourceShutdownError,
)
from .command import (
    CommandErrorCode,
    CommandException,
    CommandValidationError,
    SerializationError,
)
from .dependency import (
    DependencyCycleError,
    DependencyError,
    DependencyNotFoundError,
    DependencyOverrideError,
    DependencyTypeError,
    ProviderInitializationError,
    ScopeViolationError,
)
from .execution import (
    CapacityExceededError,
    ConcurrencyError,
    ExecutionError,
    ExecutionTimeoutError,
    ExecutorUnavailableError,
    WorkerExecutionError,
    WorkerInitializationError,
    WorkerUnavailableError,
)

__all__ = [
    "CapacityExceededError",
    "CommandErrorCode",
    "CommandException",
    "CommandValidationError",
    "ConcurrencyError",
    "ConfigurationError",
    "DependencyCycleError",
    "DependencyError",
    "DependencyNotFoundError",
    "DependencyOverrideError",
    "DependencyTypeError",
    "DuplicateRegistrationError",
    "ExecutionError",
    "ExecutionTimeoutError",
    "ExecutorUnavailableError",
    "FastInvokeError",
    "InvalidRegistrationError",
    "LifecycleError",
    "ProviderInitializationError",
    "RegistrationError",
    "ResourceError",
    "ResourceInitializationError",
    "ResourceShutdownError",
    "ScopeViolationError",
    "SerializationError",
    "WorkerExecutionError",
    "WorkerInitializationError",
    "WorkerUnavailableError",
]
