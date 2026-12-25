"""Dependency resolution and provider exception categories."""

from __future__ import annotations

from .base import FastInvokeError


class DependencyError(FastInvokeError):
    """Base class for dependency graph and resolution failures."""

    default_code = "DEPENDENCY_ERROR"
    wire_name = "DependencyError"


class DependencyNotFoundError(DependencyError):
    """Report that no provider matches an explicit dependency key."""

    default_code = "DEPENDENCY_NOT_FOUND"


class DependencyTypeError(DependencyError, TypeError):
    """Report a provider result incompatible with its registered type."""

    default_code = "DEPENDENCY_TYPE_ERROR"


class DependencyCycleError(DependencyError):
    """Report a cycle in a compiled dependency graph."""

    default_code = "DEPENDENCY_CYCLE"


class ScopeViolationError(DependencyError):
    """Report a longer-lived provider retaining a shorter-lived value."""

    default_code = "SCOPE_VIOLATION"


class ProviderInitializationError(DependencyError):
    """Report a provider failure while creating its value."""

    default_code = "PROVIDER_INITIALIZATION_ERROR"


class DependencyOverrideError(DependencyError):
    """Report an invalid dependency override operation."""

    default_code = "DEPENDENCY_OVERRIDE_ERROR"
