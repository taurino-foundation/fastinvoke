"""Encode trusted process-pool calls and reconstruct their results on the host.

The host pickles a Python callable and keyword arguments. The worker checks for an
initializer failure, decodes the call and runs it directly or starts an AnyIO loop for
an async target with a configured backend. Successful results are pickled in the worker.

A small failure record distinguishes startup, handler and serialization failures.
Explicit command failures preserve their public code and message, not arbitrary details.
Other failures report the exception type instead of forwarding its message or traceback.

Pickle can execute code while loading. This is a private channel between trusted Python
processes, never a decoder for bytes supplied by a network client.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import pickle
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Literal

import anyio

from ..exceptions import (
    CommandErrorCode,
    CommandException,
    SerializationError,
    WorkerExecutionError,
    WorkerInitializationError,
)
from ._policy import _is_async


@dataclass(frozen=True)
class _Failure:
    """Send a category and diagnostics, never exception instances or traceback data."""

    category: Literal["init", "handler", "serialize", "command"]
    name: str
    code: CommandErrorCode | None = None


_boot_error: _Failure | None = None


def _initialize(initializer: Callable[..., None] | None, args: tuple[Any, ...]) -> None:
    """Retain bootstrap errors locally rather than breaking the whole executor."""
    global _boot_error
    try:
        if initializer is not None:
            initializer(*args)
    except Exception as exc:
        _boot_error = _Failure("init", type(exc).__name__)


def _encode(func: Callable[..., Any], kwargs: dict[str, Any]) -> bytes:
    """Fail before starting a process for an unserializable call."""
    try:
        return pickle.dumps((func, kwargs))
    except Exception as exc:
        raise SerializationError("Process target and arguments must be picklable.") from exc


def _execute(payload: bytes, backend: str | None) -> bytes | _Failure:
    """Run only host-produced requests and encode results inside the child."""
    if _boot_error:
        return _boot_error
    try:
        func, kwargs = pickle.loads(payload)  # noqa: S301 - private pool, trusted host objects only
    except Exception as exc:
        return _Failure("serialize", type(exc).__name__)
    try:
        if backend and _is_async(func):
            result = anyio.run(partial(func, **kwargs), backend=backend)
        else:
            result = func(**kwargs)
    except CommandException as exc:
        return _Failure("command", exc.message, exc.code)
    except Exception as exc:
        return _Failure("handler", type(exc).__name__)
    try:
        return pickle.dumps(result)
    except Exception as exc:
        return _Failure("serialize", type(exc).__name__)


def _decode(reply: bytes | _Failure) -> Any:
    """Rebuild local errors without disclosing worker exception messages."""
    if isinstance(reply, _Failure):
        if reply.code:
            raise CommandException(reply.code, reply.name)
        error = {
            "init": WorkerInitializationError,
            "handler": WorkerExecutionError,
            "serialize": SerializationError,
        }[reply.category]
        raise error(f"Worker {reply.category} failed.", details={"type": reply.name})
    try:
        return pickle.loads(reply)  # noqa: S301 - result encoded by a trusted worker
    except Exception as exc:
        raise SerializationError("Cannot decode worker result.") from exc
