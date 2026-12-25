"""Translate application failures once at the trusted host boundary."""

import logging
from collections.abc import Callable
from typing import Any

from .concurrency import invoke
from .exceptions import (
    CommandErrorCode,
    CommandException,
    DependencyError,
    FastInvokeError,
    LifecycleError,
)
from .protocol import InvokeErrorData, InvokeResponse

log = logging.getLogger("fastinvoke")
Mapper = Callable[[Any], CommandException | InvokeErrorData]


async def failure(error: Exception, mappers: dict[type[Exception], Mapper]) -> InvokeResponse:
    """Use explicit host policy, never expose foreign exception strings or traceback data."""
    try:
        for kind in type(error).__mro__:
            if kind in mappers:
                error = await invoke(mappers[kind], error)
                if not isinstance(error, (InvokeErrorData, CommandException)):
                    raise TypeError("Expected public error data.")
                break
        if isinstance(error, InvokeErrorData):
            data = error
        elif isinstance(error, DependencyError):
            data = InvokeErrorData(
                name="DependencyError",
                code="DEPENDENCY_ERROR",
                message="Dependency resolution failed.",
            )
        elif isinstance(error, LifecycleError):
            data = InvokeErrorData(
                name="LifecycleError", code="LIFECYCLE_ERROR", message="Command lifecycle failed."
            )
        elif isinstance(error, CommandException):
            data = InvokeErrorData.from_exception(error)
            data.name = {
                CommandErrorCode.VALIDATION_ERROR: "ValidationError",
                CommandErrorCode.DEPENDENCY_ERROR: "DependencyError",
            }.get(error.code, "CommandError")
        else:
            data = InvokeErrorData.from_exception(error)
            if not isinstance(error, FastInvokeError) and data.name != "AggregateError":
                data.name = "ExecutionError"
                data.code = "EXECUTION_ERROR"
        response = InvokeResponse(ok=False, data=data.model_dump(mode="json", exclude_none=True))
        response.data.setdefault("details", None)
        response.to_bytes()
        return response
    except Exception as exc:
        log.error("Error translation failed: %s", type(exc).__name__)
        return InvokeResponse(
            ok=False,
            data={
                "name": "InvokeError",
                "code": "INTERNAL_ERROR",
                "message": "Command execution failed.",
                "details": None,
            },
        )
