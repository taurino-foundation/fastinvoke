"""Command, validation, and serialization exception contracts."""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any

from annotated_doc import Doc

from .base import FastInvokeError


class CommandErrorCode(str, Enum):
    """Stable command error codes retained from the FuncInvoke API."""

    NO_HANDLER = "NO_HANDLER"
    INVALID_PARAMS = "INVALID_PARAMS"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    DEPENDENCY_ERROR = "DEPENDENCY_ERROR"
    EXECUTION_ERROR = "EXECUTION_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    FILE_REQUIRED = "FILE_REQUIRED"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    INVALID_FILE = "INVALID_FILE"

    def __str__(self) -> str:
        """Return the stable wire value rather than the enum-qualified name."""
        return self.value

    def __format__(self, format_spec: str) -> str:
        """Format the stable wire value with standard string formatting rules."""
        return format(self.value, format_spec)


class CommandException(FastInvokeError):
    """Retain the established code/message/details command exception API."""

    wire_name = "CommandError"

    def __init__(
        self,
        code: Annotated[CommandErrorCode, Doc("The stable command error category.")],
        message: Annotated[str, Doc("A safe explanation suitable for the command caller.")],
        details: Annotated[
            Any, Doc("Optional structured details; sanitized at the wire boundary.")
        ] = None,
    ) -> None:
        """Construct a command error without exposing internal exception state."""
        super().__init__(message, code=code.value, details=details)
        self.code = code


class CommandValidationError(CommandException):
    """Report invalid command arguments using the stable validation code."""

    wire_name = "ValidationError"

    def __init__(self, message: str, details: Any = None) -> None:
        """Create a typed validation error while preserving old code values."""
        super().__init__(CommandErrorCode.VALIDATION_ERROR, message, details)


class SerializationError(FastInvokeError):
    """Report a result or error object that cannot satisfy the wire format."""

    default_code = "SERIALIZATION_ERROR"
    wire_name = "SerializationError"
