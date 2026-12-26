"""Normalize command payloads and convert handler results to wire data.

Input validation maps accepted aliases to model keys and rejects unknown or duplicate
arguments. The compiled Pydantic model supplies validated Python values, including
nested model instances. Validation failures expose limited field locations and
categories rather than raw inputs or validator messages.

Output conversion handles containers recursively, represents finite Decimal values as
strings and delegates other supported objects to the compatibility encoder. It rejects
colliding normalized dictionary keys. A final JSON compatibility check runs before
returning the value; conversion failures become SerializationError with the original
exception chained.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any

from annotated_doc import Doc
from pydantic import ValidationError

from ._compat import CompatBaseModel, _encode
from .exceptions import (
    CommandErrorCode,
    CommandException,
    CommandValidationError,
    SerializationError,
)
from .protocol import _check_json


def _convert(value: Any, depth: int = 0) -> Any:
    """Check data before native encoders can collapse keys or stringify NaN."""
    if depth > 64:
        raise ValueError("Result exceeds the wire depth limit")
    if value is None or type(value) in (str, bool, int, float):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Nonfinite decimal")
        return str(value)
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            name = key if type(key) is str else next(iter(_encode({key: None})))
            if name in result:
                raise ValueError("Duplicate normalized result key")
            result[name] = _convert(item, depth + 1)
        return result
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_convert(item, depth + 1) for item in value]
    return _encode(value)


def to_wire(
    value: Annotated[Any, Doc("Result returned by an application command.")],
) -> Annotated[Any, Doc("JSON data within MessagePack numeric limits.")]:
    """Normalize native results and reject incompatible values before dispatch succeeds."""
    try:
        result = _convert(value)
        _check_json(result)
        return result
    except Exception as error:
        raise SerializationError("Command result cannot be serialized.") from error


def _validate(
    model: type[CompatBaseModel] | None,
    aliases: dict[str, str],
    names: list[str],
    args: dict[str, Any] | None,
) -> dict[str, Any]:
    """Normalize command aliases once and never echo input values or validator messages."""
    if args is None:
        args = {}
    if not isinstance(args, dict) or (model is None and args):
        raise CommandException(CommandErrorCode.INVALID_PARAMS, "Unexpected command arguments.")
    if model is None:
        return {}
    message = "Command argument validation failed."
    normalized = {}
    try:
        _check_json(args)
        for key, value in args.items():
            target = aliases.get(key)
            if target is None or target in normalized:
                raise CommandValidationError(message, [{"loc": [], "type": "unexpected_argument"}])
            normalized[target] = value
        validated = model.model_validate(normalized)
    except ValidationError as error:
        details = []
        for issue in error.errors()[:64]:
            loc = issue["loc"]
            field = loc[0] if loc and loc[0] in aliases else None
            kind = "missing" if issue["type"] in ("missing", "value_error.missing") else "invalid"
            details.append({"loc": [field] if field else [], "type": kind})
        raise CommandValidationError(message, details) from error
    except (ValueError, TypeError, OverflowError) as error:
        raise CommandValidationError(message) from error
    return {name: getattr(validated, name) for name in names}
