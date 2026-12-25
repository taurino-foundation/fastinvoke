"""Regression tests for FastInvoke's single public exception hierarchy."""

from __future__ import annotations

from fastinvoke.exceptions import (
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


def test_all_library_errors_share_one_catchable_base() -> None:
    """Let applications catch every FastInvoke-defined error at one boundary."""
    errors = (
        ConfigurationError("config"),
        RegistrationError("registration"),
        DuplicateRegistrationError("duplicate"),
        InvalidRegistrationError("invalid"),
        DependencyError("dependency"),
        DependencyNotFoundError("missing"),
        DependencyTypeError("type"),
        DependencyCycleError("cycle"),
        DependencyOverrideError("override"),
        ScopeViolationError("scope"),
        ProviderInitializationError("provider"),
        ResourceError("resource"),
        ResourceInitializationError("resource init"),
        ResourceShutdownError("resource shutdown"),
        LifecycleError("lifecycle"),
        CommandException(CommandErrorCode.DEPENDENCY_ERROR, "command"),
        CommandValidationError("validation"),
        SerializationError("serialization"),
        ExecutionError("execution"),
        ExecutorUnavailableError("executor"),
        ExecutionTimeoutError("timeout"),
        WorkerInitializationError("worker init"),
        WorkerExecutionError("worker execution"),
        WorkerUnavailableError("worker missing"),
        ConcurrencyError("concurrency"),
        CapacityExceededError("capacity"),
    )
    assert all(isinstance(error, FastInvokeError) for error in errors)


def test_command_exception_preserves_legacy_code_message_and_details() -> None:
    """Retain the old CommandException constructor and observable attributes."""
    error = CommandException(
        CommandErrorCode.INVALID_PARAMS,
        "Invalid arguments.",
        {"field": "count"},
    )
    assert error.code is CommandErrorCode.INVALID_PARAMS
    assert error.message == "Invalid arguments."
    assert error.details == {"field": "count"}
    assert str(error) == "Invalid arguments."


def test_exception_cause_uses_python_chaining_without_rewrapping() -> None:
    """Allow normal Python exception chaining for diagnostic causes."""
    cause = ValueError("bad provider")
    try:
        raise DependencyError("Dependency failed.") from cause
    except DependencyError as error:
        assert error.__cause__ is cause
