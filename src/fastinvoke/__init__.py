"""Expose the public FastInvoke API through a single package namespace.

This package initializer re-exports the original objects from the command, dependency,
execution, protocol and exception modules. For example, importing CommandRegistry here
gives callers the same class as importing it from command_registry, not a wrapper or a
shared registry instance.

The explicit __all__ list defines the names exported by a wildcard import. Applications
still create and own their registries and choose how to transport requests. Importing
the package does not start a server, an event loop or a pool of workers.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from .background import BackgroundTask, BackgroundTasks
from .command_registry import CommandRegistry
from .commands import CompiledCommand, compile_command
from .datastructures import File, UploadFile
from .dependencies import (
    CompiledDependencyGraph,
    DependencyContainer,
    DependencyKey,
    DependencyResolver,
    Depends,
    FactoryProvider,
    InvocationScope,
    ObjectProvider,
    Provider,
    ResourceProvider,
    Scope,
    SelectorProvider,
    SingletonProvider,
)
from .exceptions import (
    CapacityExceededError,
    CommandErrorCode,
    CommandException,
    CommandValidationError,
    ConcurrencyError,
    ConfigurationError,
    DependencyCycleError,
    DependencyError,
    DependencyNotFoundError,
    DependencyOverrideError,
    DependencyTypeError,
    DuplicateRegistrationError,
    ExecutionError,
    ExecutionTimeoutError,
    ExecutorUnavailableError,
    FastInvokeError,
    InvalidRegistrationError,
    LifecycleError,
    ProviderInitializationError,
    RegistrationError,
    ResourceError,
    ResourceInitializationError,
    ResourceShutdownError,
    ScopeViolationError,
    SerializationError,
    WorkerExecutionError,
    WorkerInitializationError,
    WorkerUnavailableError,
)
from .execution import ExecutionEngine, ExecutionMode, ExecutionStrategy, cancellation_requested
from .protocol import InvokeErrorData, InvokeRequest, InvokeResponse

__all__ = [
    "BackgroundTask",
    "BackgroundTasks",
    "CapacityExceededError",
    "CommandErrorCode",
    "CommandException",
    "CommandRegistry",
    "CommandValidationError",
    "CompiledCommand",
    "CompiledDependencyGraph",
    "ConcurrencyError",
    "ConfigurationError",
    "DependencyContainer",
    "DependencyCycleError",
    "DependencyError",
    "DependencyKey",
    "DependencyNotFoundError",
    "DependencyOverrideError",
    "DependencyResolver",
    "DependencyTypeError",
    "Depends",
    "DuplicateRegistrationError",
    "ExecutionEngine",
    "ExecutionError",
    "ExecutionMode",
    "ExecutionStrategy",
    "ExecutionTimeoutError",
    "ExecutorUnavailableError",
    "FactoryProvider",
    "FastInvokeError",
    "File",
    "InvalidRegistrationError",
    "InvocationScope",
    "InvokeErrorData",
    "InvokeRequest",
    "InvokeResponse",
    "LifecycleError",
    "ObjectProvider",
    "Provider",
    "ProviderInitializationError",
    "RegistrationError",
    "ResourceError",
    "ResourceInitializationError",
    "ResourceProvider",
    "ResourceShutdownError",
    "Scope",
    "ScopeViolationError",
    "SelectorProvider",
    "SerializationError",
    "SingletonProvider",
    "UploadFile",
    "WorkerExecutionError",
    "WorkerInitializationError",
    "WorkerUnavailableError",
    "cancellation_requested",
    "compile_command",
]
