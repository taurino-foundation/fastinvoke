"""Define request, response and error models for transport adapters.

InvokeRequest normalizes legacy input names, rejects duplicate spellings and accepts
only an object or null for arguments. Callback identifiers are strict unsigned 32-bit
integers. The JSON checker bounds nesting, checks string keys and rejects nonfinite
numbers and integers outside the supported MessagePack range.

InvokeResponse serializes the ok and data fields. The adapter handles request
correlation. A private callback stays outside the envelope and is removed before it is
awaited, so repeated drains do not repeat the same work.

InvokeErrorData converts exceptions and nested groups into bounded public records.
Detail conversion limits depth, collection size and text, and redacts matching sensitive
keys. This is not a substitute for choosing safe public messages. Base exceptions
outside Exception are re-raised rather than encoded.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import builtins
import importlib
import logging
import math
from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Annotated, Any, Optional

import msgpack
from annotated_doc import Doc
from pydantic import Field, PrivateAttr, StrictBool, StrictInt, StrictStr, conint
from typing_extensions import Self, TypeAlias

from ._compat import PYDANTIC_V2, CompatBaseModel, before_validator
from .background import BackgroundTasks
from .exceptions import CommandErrorCode, FastInvokeError, SerializationError

if TYPE_CHECKING:
    UInt32: TypeAlias = int
elif PYDANTIC_V2:
    UInt32 = Annotated[StrictInt, Field(ge=0, le=0xFFFF_FFFF)]
else:
    UInt32 = conint(strict=True, ge=0, le=0xFFFF_FFFF)
MAX_ERROR_DEPTH = 5
MAX_DETAIL_ITEMS = 64
MAX_TEXT_LENGTH = 1024
SENSITIVE_KEY_PARTS = (
    "secret",
    "password",
    "token",
    "credential",
    "authorization",
    "path",
    "payload",
)
LEGACY_REQUEST_FIELDS = (
    ("method", "cmd"),
    ("result_id", "callback"),
    ("error_id", "error"),
    ("args", "payload"),
)
_EXCEPTION_GROUP_TYPE = getattr(builtins, "ExceptionGroup", None)
if _EXCEPTION_GROUP_TYPE is None:
    _EXCEPTION_GROUP_TYPE = importlib.import_module("exceptiongroup").ExceptionGroup


def _check_json(value: Any, depth: int = 0) -> None:
    """Reject coercion, cycles and values not representable by both wire formats."""
    if depth > 64:
        raise ValueError("JSON nesting exceeds 64 levels.")
    if value is None or type(value) is bool:
        return
    if type(value) is str:
        value.encode("utf-8")
        return
    if type(value) is int and -(2**63) <= value < 2**64:
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) is list:
        for item in value:
            _check_json(item, depth + 1)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("JSON keys must be strings.")
            key.encode("utf-8")
            _check_json(item, depth + 1)
        return
    raise ValueError("Expected interoperable JSON data.")


class InvokeRequest(CompatBaseModel):
    """Strict request envelope accepted by a transport adapter."""

    method: Annotated[StrictStr, Doc("Name of the registered Python command.")]
    result_id: Annotated[UInt32, Doc("Unsigned 32-bit ID for the successful result.")]
    error_id: Annotated[UInt32, Doc("Unsigned 32-bit ID for a command rejection.")]
    args: Annotated[
        Optional[dict[str, Any]], Doc("Named JSON arguments, separate from injections.")
    ] = None
    options: Annotated[Optional[Any], Doc("Optional transport-neutral command options.")] = None

    @before_validator
    def _migrate_legacy_fields(cls, value: Any) -> Any:
        """Normalize old request names and reject ambiguous duplicate aliases."""
        if not isinstance(value, Mapping):
            return value
        normalized = dict(value)
        for canonical, legacy in LEGACY_REQUEST_FIELDS:
            if canonical in normalized and legacy in normalized:
                raise ValueError(f"Request cannot contain both {canonical!r} and {legacy!r} fields")
            if legacy in normalized:
                normalized[canonical] = normalized.pop(legacy)
        if normalized.get("args") is not None and type(normalized["args"]) is not dict:
            raise ValueError("Arguments must be an object or null.")
        for key in ("method", "args", "options"):
            _check_json(normalized.get(key))
        return normalized

    @classmethod
    def from_any(cls, value: Any) -> Self:
        """Validate a mapping using the canonical and documented legacy fields."""
        return cls.model_validate(value)


class InvokeResponse(CompatBaseModel):
    """Transport-neutral success or failure envelope with stable field names."""

    ok: Annotated[StrictBool, Doc("Whether the command completed successfully.")]
    data: Annotated[Any, Doc("JSON-compatible result data or structured InvokeErrorData.")]

    _pending: Optional[Callable[[], Awaitable[None]]] = PrivateAttr(default=None)

    def attach_background(
        self,
        tasks: Annotated[
            BackgroundTasks | Callable[[], Awaitable[None]], Doc("Owned post-send work.")
        ],
    ) -> None:
        """Keep the callback private and prevent accidental resource replacement."""
        if self._pending is not None:
            from .exceptions import LifecycleError

            raise LifecycleError("Background work already attached.")
        self._pending = tasks

    async def run_background(self) -> None:
        """Consume work at most once; never rewrite a sent response on failure."""
        callback, self._pending = self._pending, None
        if callback is not None:
            try:
                await callback()
            except Exception as exc:
                logging.getLogger(__name__).error(
                    "Background task execution failed: %s", type(exc).__name__
                )

    def to_bytes(self) -> Annotated[bytes, Doc("MessagePack encoding of the response envelope.")]:
        """Serialize the envelope; translate invalid result data at this boundary."""
        try:
            packed = msgpack.packb(self.model_dump(mode="json"), use_bin_type=True)
        except (TypeError, ValueError, OverflowError) as error:
            raise SerializationError(
                "Command response data cannot be serialized.",
                details={"type": type(error).__name__},
            ) from error
        if not isinstance(packed, bytes):
            raise SerializationError("MessagePack serializer returned a non-byte result.")
        return packed


class InvokeErrorData(CompatBaseModel):
    """Bounded, JSON-safe data from which a JavaScript adapter can construct Error."""

    name: Annotated[StrictStr, Doc("Allowlisted JavaScript-compatible error class name.")]
    message: Annotated[StrictStr, Doc("Safe public English message; never a traceback.")]
    code: Annotated[StrictStr, Doc("Stable FastInvoke machine-readable error code.")]
    details: Annotated[Optional[Any], Doc("Bounded JSON-safe details or null.")] = None
    cause: Annotated[Optional[Any], Doc("Optional explicit JSON-safe cause or error data.")] = None
    errors: Annotated[
        Optional[list[InvokeErrorData]], Doc("Bounded independent errors, when aggregated.")
    ] = None

    @before_validator
    def _sanitize_fields(cls, value: Any) -> Any:
        """Sanitize nested diagnostics before model validation or serialization."""
        if not isinstance(value, Mapping):
            return value
        normalized = dict(value)
        for field_name in ("details", "cause"):
            if field_name in normalized:
                normalized[field_name] = _safe_json(normalized[field_name])
        if "errors" in normalized:
            items = normalized["errors"]
            normalized["errors"] = (
                list(items[:MAX_DETAIL_ITEMS]) if isinstance(items, (list, tuple)) else None
            )
        return normalized

    @classmethod
    def from_exception(
        cls,
        error: BaseException,
        *,
        _depth: int = 0,
    ) -> Self:
        """Map library errors safely and hide arbitrary foreign exception text."""
        if not isinstance(error, Exception):
            raise error
        if _depth >= MAX_ERROR_DEPTH:
            return cls(
                name="InvokeError",
                message="Additional error details were truncated.",
                code="ERROR_TRUNCATED",
            )
        if _EXCEPTION_GROUP_TYPE is not None and isinstance(error, _EXCEPTION_GROUP_TYPE):
            members = getattr(error, "exceptions", ())
            if isinstance(members, tuple):
                return cls(
                    name="AggregateError",
                    message="Several independent command errors occurred.",
                    code="INTERNAL_ERROR",
                    errors=[
                        cls.from_exception(item, _depth=_depth + 1)
                        for item in members[:MAX_DETAIL_ITEMS]
                    ],
                )
        if isinstance(error, FastInvokeError):
            return cls(
                name=error.wire_name,
                message=error.message[:MAX_TEXT_LENGTH],
                code=str(error.code),
                details=error.details,
            )
        return cls(
            name="Error",
            message="Command execution failed.",
            code=CommandErrorCode.INTERNAL_ERROR.value,
        )


if PYDANTIC_V2:
    InvokeErrorData.model_rebuild()
else:
    InvokeErrorData.update_forward_refs()


def _safe_json(value: Any, depth: int = 0) -> Any:
    """Reduce arbitrary diagnostic data to bounded JSON values without repr leaks."""
    if isinstance(value, InvokeErrorData):
        value = value.model_dump(mode="json")
    if depth >= MAX_ERROR_DEPTH:
        return "<truncated>"
    if type(value) is int:
        return value if -(2**63) <= value < 2**64 else "<out of range>"
    if value is None or type(value) is bool:
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else "<non-finite number>"
    if isinstance(value, str):
        return value[:MAX_TEXT_LENGTH].encode("utf-8", "replace").decode()
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= MAX_DETAIL_ITEMS:
                result["<truncated>"] = True
                break
            if not isinstance(key, str):
                continue
            safe_key = key[:MAX_TEXT_LENGTH]
            if any(part in key.casefold() for part in SENSITIVE_KEY_PARTS):
                result[safe_key] = "<redacted>"
            else:
                result[safe_key] = _safe_json(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_safe_json(item, depth + 1) for item in value[:MAX_DETAIL_ITEMS]]
    return "<unserializable>"
