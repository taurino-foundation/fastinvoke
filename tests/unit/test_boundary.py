"""Strict data boundary regressions."""

import pytest
from pydantic import ValidationError

from fastinvoke import FastInvokeError, InvokeErrorData, InvokeRequest, InvokeResponse


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), object(), {1: "bad"}, 2**80, b"bytes"])
def test_invalid_json(bad):
    """Reject non-interoperable input before dispatch."""
    with pytest.raises(ValidationError):
        InvokeRequest.from_any({"method": "x", "result_id": 0, "error_id": 1, "args": {"x": bad}})


def test_large_error():
    """Bound diagnostics to MessagePack integers even on the failure path."""
    data = InvokeErrorData.from_exception(FastInvokeError("failed", details=2**90))
    assert InvokeResponse(ok=False, data=data.model_dump()).to_bytes()
