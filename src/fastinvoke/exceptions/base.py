"""Define the common exception state and shared infrastructure errors.

FastInvokeError passes the message to Exception and retains a message, code and optional
details for callers. Subclasses supply default codes and can specialize the public wire
name through class attributes. Constructors store details without performing transport
sanitization.

Separate branches distinguish configuration and registration problems from lifecycle
misuse and resource acquisition or shutdown failures. Multiple inheritance also allows
selected errors to be caught as built-in TypeError, ValueError or RuntimeError
instances.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from typing import Annotated, Any, ClassVar

from annotated_doc import Doc


class FastInvokeError(Exception):
    """Base class for every error intentionally raised by FastInvoke."""

    default_code: ClassVar[str] = "FASTINVOKE_ERROR"
    wire_name: ClassVar[str] = "InvokeError"

    def __init__(
        self,
        message: Annotated[str, Doc("A safe, user-facing English explanation.")],
        *,
        code: Annotated[str | None, Doc("An optional stable machine-readable error code.")] = None,
        details: Annotated[
            Any, Doc("Optional structured diagnostic data for explicit serialization.")
        ] = None,
    ) -> None:
        """Store a stable code and the original message without altering chaining."""
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.details = details


class ConfigurationError(FastInvokeError):
    """Report invalid library or application configuration."""

    default_code = "CONFIGURATION_ERROR"


class RegistrationError(FastInvokeError):
    """Report an invalid or conflicting registration declaration."""

    default_code = "REGISTRATION_ERROR"


class DuplicateRegistrationError(RegistrationError, ValueError):
    """Report an attempt to register the same key more than once."""

    default_code = "DUPLICATE_REGISTRATION"


class InvalidRegistrationError(RegistrationError, TypeError, ValueError):
    """Report a registration whose callable or type contract is invalid."""

    default_code = "INVALID_REGISTRATION"


class LifecycleError(FastInvokeError, RuntimeError):
    """Report an operation that conflicts with container lifecycle state."""

    default_code = "LIFECYCLE_ERROR"


class ResourceError(FastInvokeError):
    """Base class for managed-resource setup and teardown failures."""

    default_code = "RESOURCE_ERROR"
    wire_name = "ResourceError"


class ResourceInitializationError(ResourceError):
    """Report failure while acquiring a managed resource."""

    default_code = "RESOURCE_INITIALIZATION_ERROR"


class ResourceShutdownError(ResourceError):
    """Report failure while releasing a managed resource."""

    default_code = "RESOURCE_SHUTDOWN_ERROR"
