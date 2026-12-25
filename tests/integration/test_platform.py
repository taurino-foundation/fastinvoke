"""Exercise optional host and worker backends only where supported."""

import multiprocessing as mp
import os

import anyio
import pytest

from fastinvoke import ExecutionEngine, ExecutionMode


@pytest.mark.skipif("forkserver" not in mp.get_all_start_methods(), reason="forkserver unavailable")
@pytest.mark.asyncio
async def test_forkserver():
    """Use a caller-selected multiprocessing context without changing global policy."""
    engine = ExecutionEngine(mp_context=mp.get_context("forkserver"))
    try:
        assert await engine.run(os.getpid, {}, ExecutionMode.PROCESS) != os.getpid()
    finally:
        await engine.aclose()


def test_uvloop():
    """Confirm host-selected uvloop is retained across an async dispatch."""
    uvloop = pytest.importorskip("uvloop")
    import asyncio

    async def current():
        """Read the host's running loop."""
        return asyncio.get_running_loop()

    async def check():
        """Do not install a global policy."""
        e = ExecutionEngine()
        try:
            assert isinstance(await e.run(current, {}, ExecutionMode.AUTO), uvloop.Loop)
        finally:
            await e.aclose()

    anyio.run(check, backend_options={"use_uvloop": True})
