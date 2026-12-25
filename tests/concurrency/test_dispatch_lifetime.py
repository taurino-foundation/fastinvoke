"""Do not let abandoned threads outlive injected resources."""

import threading
from typing import Annotated

import pytest

import fastinvoke as v


@pytest.mark.anyio
async def test_worker_lifetime():
    """Cleanup must follow the actual worker return, not just its deadline."""
    events = []

    def service():
        """Record the release order."""
        try:
            yield 1
        finally:
            events.append("cleanup")

    engine = v.ExecutionEngine(timeout=0.1)
    try:
        async with v.CommandRegistry(engine=engine) as r:
            r.container.register(int, v.ResourceProvider(service), scope=v.Scope.INVOCATION)

            @r.command()
            def wait(x: Annotated[int, v.Depends()]):
                """Finish after receiving the cooperative stop event."""
                delay = threading.Event()
                for _ in range(150):
                    if v.cancellation_requested():
                        break
                    delay.wait(0.01)
                delay.wait(0.03)
                events.append("done")

            response = await r.dispatch({"method": "wait", "result_id": 1, "error_id": 2})
            assert not response.ok
    finally:
        await engine.aclose()
    assert events == ["done", "cleanup"]


@pytest.mark.anyio
async def test_awaitable_return():
    """A sync wrapper can return a coroutine to be awaited on the host."""
    async with v.CommandRegistry() as r:

        async def inner():
            """Produce a JSON scalar."""
            return 42

        @r.command()
        def wrapped():
            """Return a host awaitable from a thread."""
            return inner()

        response = await r.dispatch({"method": "wrapped", "result_id": 1, "error_id": 2})
        assert response.ok and response.data == 42
