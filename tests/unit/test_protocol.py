"""Tests for canonical invocation protocol and safe JavaScript error data."""

from __future__ import annotations

import asyncio
import builtins
import importlib
import json

import msgpack
import pytest
from pydantic import ValidationError

from fastinvoke.exceptions import DependencyError, FastInvokeError, SerializationError
from fastinvoke.protocol import InvokeErrorData, InvokeRequest, InvokeResponse


@pytest.mark.parametrize("invalid_id", [True, False, "1", 1.0, -1, 2**32])
def test_request_ids_reject_non_uint32_values(invalid_id: object) -> None:
    """Do not coerce bool, text, floats, negatives, or values over UInt32."""
    with pytest.raises(ValidationError):
        InvokeRequest.model_validate({"method": "ping", "result_id": invalid_id, "error_id": 2})


def test_request_accepts_uint32_boundaries_and_serializes_canonical_names() -> None:
    """Keep valid boundary IDs and emit only the new wire field names."""
    request = InvokeRequest.model_validate(
        {"method": "ping", "result_id": 0, "error_id": 2**32 - 1, "args": None}
    )
    dumped = request.model_dump(mode="json")
    assert dumped == {
        "method": "ping",
        "result_id": 0,
        "error_id": 2**32 - 1,
        "args": None,
        "options": None,
    }


def test_legacy_request_names_are_accepted_but_never_emitted() -> None:
    """Map the old protocol fields into the canonical request contract."""
    request = InvokeRequest.model_validate(
        {
            "cmd": "ping",
            "callback": 7,
            "error": 8,
            "payload": {"value": 3},
        }
    )
    assert request.method == "ping"
    assert request.result_id == 7
    assert request.error_id == 8
    assert request.args == {"value": 3}
    assert set(request.model_dump(mode="json")) == {
        "method",
        "result_id",
        "error_id",
        "args",
        "options",
    }


@pytest.mark.parametrize(
    "pair",
    [("method", "cmd"), ("result_id", "callback"), ("error_id", "error"), ("args", "payload")],
)
def test_request_rejects_competing_legacy_and_canonical_fields(pair: tuple[str, str]) -> None:
    """Reject ambiguous aliases instead of choosing either provided value."""
    canonical, legacy = pair
    values: dict[str, object] = {
        "method": "ping",
        "result_id": 1,
        "error_id": 2,
        "args": None,
    }
    values[legacy] = values[canonical]
    with pytest.raises(ValidationError, match="both"):
        InvokeRequest.model_validate(values)


def test_request_rejects_unknown_fields() -> None:
    """Prevent hidden or injected values from crossing the request boundary."""
    with pytest.raises(ValidationError):
        InvokeRequest.model_validate(
            {"method": "ping", "result_id": 1, "error_id": 2, "service": "forged"}
        )


def test_response_envelope_keeps_ok_and_data() -> None:
    """Serialize successful replies with the existing transport-neutral envelope."""
    response = InvokeResponse(ok=True, data={"pong": True})
    assert response.model_dump(mode="json") == {"ok": True, "data": {"pong": True}}


def test_error_data_sanitizes_details_and_unknown_exception_messages() -> None:
    """Expose safe structured details but hide arbitrary foreign exception text."""
    known = DependencyError("Dependency unavailable.", details={"bad": object(), "safe": 4})
    data = InvokeErrorData.from_exception(known)
    encoded = data.model_dump(mode="json")
    json.dumps(encoded)
    assert encoded["name"] == "DependencyError"
    assert encoded["message"] == "Dependency unavailable."
    assert encoded["details"] == {"bad": "<unserializable>", "safe": 4}

    hidden = InvokeErrorData.from_exception(ValueError("password=secret"))
    assert hidden.message == "Command execution failed."
    assert "secret" not in json.dumps(hidden.model_dump(mode="json"))


def test_error_data_bounds_recursion_depth() -> None:
    """Truncate deeply nested diagnostic values into finite JSON data."""
    details: dict[str, object] = {"value": "done"}
    for _ in range(20):
        details = {"nested": details}
    error = FastInvokeError("failure", details=details)
    wire = InvokeErrorData.from_exception(error).model_dump(mode="json")
    assert len(json.dumps(wire)) < 4096


def test_error_details_redact_sensitive_mapping_keys() -> None:
    """Redact values whose explicit detail key marks them as credentials or paths."""
    data = InvokeErrorData.from_exception(
        FastInvokeError(
            "request failed",
            details={"api_token": "secret", "path": "C:/private", "safe": "visible"},
        )
    )
    assert data.details == {
        "api_token": "<redacted>",
        "path": "<redacted>",
        "safe": "visible",
    }


def test_error_conversion_preserves_cancellation() -> None:
    """Never turn cancellation into an ordinary serializable command error."""
    cancellation = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError) as raised:
        InvokeErrorData.from_exception(cancellation)
    assert raised.value is cancellation


def test_exception_group_becomes_bounded_aggregate_error() -> None:
    """Represent multiple failures with safe children and no group message leak."""
    group_type = getattr(builtins, "ExceptionGroup", None)
    if group_type is None:
        group_type = importlib.import_module("exceptiongroup").ExceptionGroup
    group = group_type("unsafe group detail", [ValueError("private"), DependencyError("offline")])
    data = InvokeErrorData.from_exception(group)
    assert data.name == "AggregateError"
    assert data.message == "Several independent command errors occurred."
    assert [item.message for item in data.errors or []] == [
        "Command execution failed.",
        "offline",
    ]
    assert "private" not in json.dumps(data.model_dump(mode="json"))


def test_response_messagepack_roundtrip_and_serialization_failure() -> None:
    """Preserve the response envelope and expose a typed error for invalid data."""
    packed = InvokeResponse(ok=True, data={"pong": True}).to_bytes()
    assert msgpack.unpackb(packed, raw=False) == {"ok": True, "data": {"pong": True}}
    with pytest.raises(SerializationError):
        InvokeResponse(ok=True, data=object()).to_bytes()
