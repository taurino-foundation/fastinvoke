"""Serve the local React lab over loopback WebSockets. A registry per tab isolates injected session state; dispatch validates calls and run_background keeps resources alive until post-send tasks finish. See README.md for startup."""

import asyncio
import base64
import io
import json
import os
import secrets
import sys
import threading
import webbrowser
from builtins import ExceptionGroup
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import msgpack
import pydantic
from pydantic import Field
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

import fastinvoke as v

trace: ContextVar[list[str]] = ContextVar("trace")


@dataclass
class Session:
    """One context per connected browser."""

    key: str


def cpu(n: Annotated[int, Field(ge=1, le=100000)] = 5000):
    """Run an importable function inside a real spawn worker."""
    return {"pid": os.getpid(), "sum": sum(i * i for i in range(n))}


async def resource():
    """Make cleanup visible to the caller after background tasks."""
    log = trace.get()
    log.append("open")
    try:
        yield secrets.token_hex(4)
    finally:
        log.append("close")


def label(source: Annotated[str, v.Depends("source")]) -> str:
    """Compose a trusted named dependency."""
    return "db:" + source


def configure(r):
    """Register a fixed, bounded set of commands for this connection."""
    c = r.container
    c.register_singleton(str, "local", name="source")
    c.register_factory(str, label, name="label")
    c.register(str, v.ResourceProvider(resource), scope=v.Scope.INVOCATION, name="lease")
    c.register(str, v.FactoryProvider(lambda: secrets.token_hex(6)), name="fresh")
    c.register(
        str,
        v.SingletonProvider(lambda: secrets.token_hex(6)),
        name="single",
        scope=v.Scope.SINGLETON,
    )
    c.register(
        str, v.SelectorProvider(lambda: "de", {"de": v.ObjectProvider("Hallo")}), name="greeting"
    )
    c.validate()
    r.bind(Session(secrets.token_hex(4)))
    r.register("cpu", cpu, execution=v.ExecutionMode.PROCESS)
    r.map_error(
        LookupError,
        lambda _: v.CommandException(
            v.CommandErrorCode.INVALID_PARAMS, "Kein Treffer", {"token": "private"}
        ),
    )

    @r.before
    async def before(method, args):
        """Trace without recording user data."""
        trace.get().append("before")

    @r.after
    async def after(method, args, reply):
        """Record the actual registry outcome."""
        trace.get().append("after:ok" if reply["ok"] else "after:error")

    @r.command()
    async def greet(
        ctx: Session,
        greeting: Annotated[str, v.Depends("greeting")],
        first_name: Annotated[str, Field(min_length=1, max_length=48)] = "Fast",
    ):
        """Combine validation, camelCase input and injected context."""
        return {"text": f"{greeting}, {first_name}!", "session": ctx.key}

    @r.command()
    async def wait(ms: Annotated[int, Field(ge=0, le=2500)] = 120):
        """Yield to other requests on this connection."""
        await asyncio.sleep(ms / 1000)
        return {"ms": ms, "thread": threading.get_ident()}

    @r.command()
    def thread():
        """Report the actual thread and process."""
        return {"thread": threading.get_ident(), "pid": os.getpid()}

    @r.command()
    async def scopes(
        a: Annotated[str, v.Depends("lease")],
        b: Annotated[str, v.Depends("lease")],
        x: Annotated[str, v.Depends("fresh")],
        y: Annotated[str, v.Depends("fresh")],
        single: Annotated[str, v.Depends("single")],
    ):
        """Expose scope identities, not service objects."""
        return {"invocation": [a, b], "transient": [x, y], "singleton": single}

    @r.command()
    async def overrides():
        """Exercise nested overrides with rollback in a fixed graph."""

        async def read():
            return await c.resolve(str, name="label")

        out = [await read()]
        with c.override(str, "test", name="source"):
            out.append(await read())
            with c.override(str, "inner", name="source"):
                out.append(await read())
            out.append(await read())
        return [*out, await read()]

    @r.command()
    async def background(tasks: v.BackgroundTasks, lease: Annotated[str, v.Depends("lease")]):
        """Defer work until after the reply is sent."""

        async def finish():
            await asyncio.sleep(0.15)
            trace.get().append("background:" + lease)

        tasks.add_task(finish)
        return {"lease": lease}

    @r.command()
    async def upload(blob: Annotated[v.UploadFile, v.File(max_bytes=65536)]):
        """Read an in-memory upload, never a path."""
        data = await blob.read()
        return {"bytes": len(data), "cursor": await blob.tell(), "prefix": data[:12].hex()}

    @r.command()
    async def graph():
        """Inspect registered keys without exposing values."""
        return {"providers": c.describe(), "order": [key.name for key in c.traverse()]}

    @r.command()
    async def missing(service: Annotated[int, v.Depends()]):
        """Unregistered dependency; must never execute."""
        return service

    @r.command()
    async def mapped():
        """Translate a private lookup failure."""
        raise LookupError("private")

    @r.command()
    async def group():
        """Report two independent failures through AggregateError."""
        raise ExceptionGroup(
            "private", [ValueError("private"), v.DependencyError("Service unavailable")]
        )

    @r.command()
    async def invalid():
        """Reject non-finite wire values."""
        return float("nan")

    @r.command()
    async def overload():
        """Use a separate engine so the demonstration cannot starve the transport."""
        e = v.ExecutionEngine(max_workers=1, max_queue=0)
        started = asyncio.Event()

        async def hold():
            started.set()
            await asyncio.sleep(0.1)

        task = asyncio.create_task(e.run(hold, {}, v.ExecutionMode.AUTO))
        try:
            await started.wait()
            await e.run(hold, {}, v.ExecutionMode.AUTO)
        finally:
            await task
            await e.aclose()

    @r.command()
    async def deadline():
        """Show a server-side deadline, not a local Promise timeout."""
        e = v.ExecutionEngine(timeout=0.05)
        try:
            await e.run(asyncio.sleep, {"delay": 1}, v.ExecutionMode.ASYNC)
        finally:
            await e.aclose()


async def handle(ws, r, frame, req):
    """Correlate the response and report actual cleanup separately."""
    log = []
    trace.set(log)
    stream = None
    try:
        files = None
        if req.method == "upload" and "file" in frame:
            data = base64.b64decode(frame["file"], validate=True)
            stream = io.BytesIO(data)
            files = {"blob": v.UploadFile(stream, size=len(data))}
        reply = await r.dispatch(req, files=files)
        try:
            response = {
                "id": req.result_id if reply.ok else req.error_id,
                "reply": reply.model_dump(mode="json"),
            }
            await ws.send(
                msgpack.packb(response)
                if frame.get("binary")
                else json.dumps(response, allow_nan=False)
            )
            log.append("sent")
        finally:
            await reply.run_background()
        await ws.send(json.dumps({"done": req.result_id, "trace": log}))
    except ConnectionClosed:
        return
    except (ValueError, TypeError):
        await ws.close(1007, "Invalid upload or reply")
    finally:
        if stream is not None:
            stream.close()


async def main():
    """Authenticate a local file tab before allocating its registry."""
    secret = secrets.token_urlsafe(32)

    async def connect(ws):
        try:
            auth = await asyncio.wait_for(ws.recv(), 5)
            if not isinstance(auth, str) or not secrets.compare_digest(
                auth.encode(), secret.encode()
            ):
                return await ws.close(1008, "Unauthorized")
            async with v.CommandRegistry(context_type=Session) as r:
                configure(r)
                await ws.send(
                    json.dumps(
                        {
                            "schema": r.describe(),
                            "pid": os.getpid(),
                            "thread": threading.get_ident(),
                            "python": sys.version.split()[0],
                            "pydantic": pydantic.VERSION,
                        }
                    )
                )
                active = set()
                try:
                    async for raw in ws:
                        frame = json.loads(raw)
                        req = v.InvokeRequest.from_any(frame["request"])
                        if len(active) >= 12:
                            return await ws.close(1013, "Busy")
                        job = asyncio.create_task(handle(ws, r, frame, req))
                        active.add(job)
                        job.add_done_callback(active.discard)
                finally:
                    await asyncio.gather(*active, return_exceptions=True)
        except (ConnectionClosed, TimeoutError):
            return
        except (ValueError, TypeError, KeyError, RecursionError):
            await ws.close(1007, "Bad request")

    async with serve(
        connect, "127.0.0.1", 0, origins=["null"], max_size=100000, compression=None
    ) as server:
        port = server.sockets[0].getsockname()[1]
        url = Path(__file__).with_name("index.html").resolve().as_uri() + f"#{port}:{secret}"
        print(url, flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        await server.serve_forever()


if __name__ == "__main__":
    with suppress(KeyboardInterrupt):
        asyncio.run(main())
