"""Define execution modes and check handler compatibility before scheduling.

ExecutionMode distinguishes automatic selection, host coroutines, thread work and
explicit process execution. ExecutionStrategy describes the async run interface that a
custom scheduler can implement without inheriting a concrete engine class.

The async predicate examines both coroutine functions and callable objects.
validate_execution rejects mismatched explicit modes and obvious process targets such as
bound methods and local functions. It does not execute the handler or prove that the
target and its arguments can be pickled.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

import inspect
from collections.abc import Callable
from enum import Enum
from typing import Annotated, Any, Protocol

from annotated_doc import Doc

from ..exceptions import InvalidRegistrationError


class ExecutionMode(str, Enum):
    """Use native coroutines or blocking workers; AUTO never chooses a process."""

    AUTO = "auto"
    ASYNC = "async"
    THREAD = "thread"
    PROCESS = "process"


class ExecutionStrategy(Protocol):
    """Host-owned adapter; propagate cancellation and handle remote failures safely."""

    async def run(
        self,
        func: Annotated[Callable[..., Any], Doc("Registered target.")],
        kwargs: Annotated[dict[str, Any], Doc("Resolved keyword arguments.")],
    ) -> Annotated[Any, Doc("Handler result.")]:
        """Schedule a call without blocking the host loop."""
        ...


def _is_async(func: Callable[..., Any]) -> bool:
    """Recognize coroutine functions and callable instances."""
    return inspect.iscoroutinefunction(func) or inspect.iscoroutinefunction(type(func).__call__)


def validate_execution(
    func: Annotated[Callable[..., Any], Doc("Registered handler.")],
    mode: Annotated[ExecutionMode, Doc("Developer-selected scheduling policy.")],
) -> Annotated[None, Doc("Return normally for a compatible declaration.")]:
    """Reject incompatible modes before dispatch; decorators may precede module binding."""
    if not callable(func) or not isinstance(mode, ExecutionMode):
        raise InvalidRegistrationError("Expected a callable and an ExecutionMode.")
    if mode in (ExecutionMode.THREAD, ExecutionMode.ASYNC) and _is_async(func) != (
        mode is ExecutionMode.ASYNC
    ):
        raise InvalidRegistrationError("Handler does not match the selected execution mode.")
    if mode is ExecutionMode.PROCESS and (
        not getattr(func, "__module__", None)
        or "<" in getattr(func, "__qualname__", "<")
        or inspect.ismethod(func)
    ):
        raise InvalidRegistrationError("Process handlers must be importable module functions.")
