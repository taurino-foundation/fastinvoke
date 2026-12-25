"""Exercise the complete host-to-handler boundary."""

from typing import Annotated

import pytest

import fastinvoke as v


@pytest.mark.anyio
async def test_deferred_work():
    """Drain tasks once and keep private callbacks outside the envelope."""
    seen = []
    tasks = v.BackgroundTasks()
    tasks.add_task(seen.append, 1)
    reply = v.InvokeResponse(ok=True, data=2)
    reply.attach_background(tasks)
    assert reply.model_dump() == {"ok": True, "data": 2}
    await reply.run_background()
    await reply.run_background()
    assert seen == [1]


@pytest.mark.anyio
async def test_dispatch():
    """Validate external arguments and resolve trusted dependencies separately."""
    async with v.CommandRegistry() as registry:
        registry.container.register_singleton(str, "ok")

        @registry.command()
        async def ping(count: int, label: Annotated[str, v.Depends()]) -> str:
            """Repeat an injected string."""
            return label * count

        req = {"method": "ping", "result_id": 1, "error_id": 2}
        assert (await registry.dispatch(dict(req, args={"count": 2}))).data == "okok"
        assert not (await registry.dispatch(dict(req, args={"count": 1, "label": "evil"}))).ok
        assert registry.describe()["ping"]["async"]
