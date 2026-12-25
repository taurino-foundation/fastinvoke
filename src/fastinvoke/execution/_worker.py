"""Trusted, internal Python IPC only. Never accept transport bytes here."""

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
