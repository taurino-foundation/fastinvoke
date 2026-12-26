"""Translate an application exception into a command failure response.

failure searches the exception type's method resolution order for the first registered
mapper. It invokes that mapper through the sync/async adapter and accepts only public
error data or a command exception. Without a custom mapping, dependency and lifecycle
failures receive generic messages and command codes select public error names.

The resulting envelope is checked for MessagePack serialization before returning it. If
translation itself raises an ordinary exception, the fallback logs its type and returns
a fixed internal error rather than exposing the original exception text.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

import logging
from collections.abc import Callable
from typing import Any, Union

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
Mapper = Callable[[Any], Union[CommandException, InvokeErrorData]]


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
