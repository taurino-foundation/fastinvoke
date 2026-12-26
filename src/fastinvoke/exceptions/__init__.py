"""Collect FastInvoke exception classes and command error codes in one namespace.

This module re-exports the shared base, registration and lifecycle errors alongside the
command, dependency, execution and concurrency families. The explicit __all__ list
defines the public names for wildcard imports.

Each import refers to the original class, so exception matching works the same through
this namespace or its defining submodule. These exports do not install handlers or
translate failures into protocol responses.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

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
