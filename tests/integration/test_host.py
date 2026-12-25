"""Registry ownership, dispatch and error routing contracts."""

from typing import Annotated

import msgpack
import pytest

import fastinvoke as v


@pytest.mark.anyio
async def test_context_hooks_and_queue():
    """Keep the host context private and wait for transport acknowledgement."""
    events = []
    async with v.CommandRegistry(context_type=str) as r:

        @r.before
        def start(method, args):
            """Record dispatch start."""
            events.append(method)

        @r.after
        async def end(method, args, response):
            """Record dispatch completion."""
            events.append(response["ok"])

        @r.command()
        def echo(ctx: str, tasks: v.BackgroundTasks):
            """Schedule an observation after the response."""
            tasks.add_task(events.append, ctx)
            return 3

        r.bind("host")
        reply = await r.dispatch({"cmd": "echo", "callback": 3, "error": 4})
        assert reply.ok and events == ["echo", True]
        await reply.run_background()
        assert events == ["echo", True, "host"]


@pytest.mark.anyio
async def test_failure_mapping():
    """Keep foreign exceptions private unless the host explicitly maps them."""
    async with v.CommandRegistry() as r:

        @r.command()
        async def fail():
            """Simulate a private failure."""
            raise LookupError("private")

        request = {"method": "fail", "result_id": 1, "error_id": 2}
        response = await r.dispatch(request)
        assert not response.ok and response.data["code"] == "EXECUTION_ERROR"
        assert b"private" not in response.to_bytes()
        r.map_error(
            LookupError, lambda _: v.CommandException(v.CommandErrorCode.INVALID_PARAMS, "Bad key")
        )
        mapped = await r.dispatch(request)
        assert msgpack.unpackb(mapped.to_bytes())["data"]["message"] == "Bad key"
        assert (await r.dispatch(dict(request, method="unknown"))).data["code"] == "NO_HANDLER"


@pytest.mark.anyio
async def test_deferred_resource():
    """Keep invocation resources available through deferred work, not beyond."""
    events = []

    async def resource():
        """Release the token when the response drains."""
        try:
            yield "token"
        finally:
            events.append("closed")

    async with v.CommandRegistry() as r:
        r.container.register(str, v.ResourceProvider(resource), scope=v.Scope.INVOCATION)

        @r.command()
        async def use(token: Annotated[str, v.Depends()], tasks: v.BackgroundTasks):
            """Consume the injected value only after dispatch."""
            tasks.add_task(events.append, token)

        reply = await r.dispatch({"method": "use", "result_id": 1, "error_id": 2})
        assert reply.ok and not events
        await reply.run_background()
        assert events == ["token", "closed"]
