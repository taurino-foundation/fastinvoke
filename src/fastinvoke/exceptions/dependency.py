"""Classify failures in dependency planning and provider resolution.

DependencyError supplies the common catch point and wire name. Its subclasses assign
specific codes for missing registrations, incompatible values, graph cycles, lifetime
violations, provider initialization and override problems. These distinctions let Python
callers handle failures without parsing messages.

DependencyTypeError is also a TypeError. This module declares the categories; graph
construction and resolution perform the checks, and the command boundary decides which
details may be exposed.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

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
