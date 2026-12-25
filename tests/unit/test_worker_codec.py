"""Exercise the trusted worker codec and both IPC directions independently."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

import fastinvoke as v
from fastinvoke.execution import _worker, validate_execution


def _crash():
    """Simulate an application failure."""
    raise RuntimeError("hidden")


def _reject():
    """Reject with an explicitly public error."""
    raise v.CommandException(v.CommandErrorCode.INVALID_PARAMS, "rejected")


def _invalid():
    """Produce a deliberately unserializable result."""
    return lambda: None


async def _answer():
    """Exercise explicit backend selection in a synchronous worker."""
    return 42


def test_worker_codec(monkeypatch):
    """Roundtrip actual internal calls and exercise broken pipes without starting a pool."""
    monkeypatch.setattr(_worker, "_boot_error", None)
    _worker._initialize(None, ())
    for payload in (b"invalid", _worker._encode(_invalid, {})):
        with pytest.raises(v.SerializationError):
            _worker._decode(_worker._execute(payload, None))
    with pytest.raises(v.SerializationError):
        _worker._decode(b"invalid")
    with pytest.raises(v.CommandException, match="rejected"):
        _worker._decode(_worker._execute(_worker._encode(_reject, {}), None))
    with pytest.raises(v.WorkerExecutionError) as caught:
        _worker._decode(_worker._execute(_worker._encode(_crash, {}), None))
    assert "hidden" not in str(caught.value)
    assert _worker._decode(_worker._execute(_worker._encode(_answer, {}), "asyncio")) == 42
    _worker._initialize(_crash, ())
    with pytest.raises(v.WorkerInitializationError):
        _worker._decode(_worker._execute(b"", None))


def test_invalid_worker_options():
    """Reject invalid options before creating workers."""
    bad: Any = "thread"
    with pytest.raises(v.InvalidRegistrationError):
        validate_execution(_crash, bad)
    with pytest.raises(v.ConfigurationError):
        v.ExecutionEngine(initargs=(1,))
    with pytest.raises(v.ConfigurationError):
        v.ExecutionEngine(strategies={v.ExecutionMode.AUTO: bad})
    e = v.ExecutionEngine()
    e.close()
    with pytest.raises(v.ExecutorUnavailableError):
        e._submit_process(_crash, {})


@pytest.mark.anyio
async def test_dead_executor():
    """Translate submission to an already closed borrowed executor."""
    pool = ThreadPoolExecutor(1)
    pool.shutdown()
    e = v.ExecutionEngine(thread_executor=pool)
    with pytest.raises(v.WorkerUnavailableError):
        await e.run(_crash, {}, v.ExecutionMode.THREAD)
    await e.aclose()
