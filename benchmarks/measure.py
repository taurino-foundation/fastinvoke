"""Measure internal baselines and dispatch on a caller-owned asyncio loop."""

import json
import os
import platform
import statistics
import time
import tracemalloc
from collections.abc import Awaitable, Callable
from importlib.metadata import version
from typing import Annotated

import anyio

from fastinvoke import CommandRegistry, Depends, ExecutionMode, InvokeRequest, Scope


def cpu(value: int) -> int:
    """Use identical arithmetic on host, thread and spawned worker."""
    return sum(i * i for i in range(value))


async def direct(value: int) -> int:
    """Provide a local baseline without transport or validation."""
    return cpu(value)


def nested(number: Annotated[int, Depends()]) -> str:
    """Measure one recursive edge independently of dispatch."""
    return str(number)


async def sample(label: str, fn: Callable[[], Awaitable[object]], n: int = 100) -> None:
    """Print first-call latency separately from the warm median in microseconds."""
    times = []
    for _ in range(n + 1):
        start = time.perf_counter_ns()
        await fn()
        times.append((time.perf_counter_ns() - start) / 1000)
    print(f"{label}: first={times[0]:.2f} warm={statistics.median(times[1:]):.2f} n={n}")


async def main() -> None:
    """Benchmark local calls, scopes, encoding, parallel batches and worker submission."""
    print(
        platform.platform(),
        platform.python_version(),
        version("pydantic"),
        version("anyio"),
        "asyncio",
        os.cpu_count(),
    )
    tracemalloc.start()
    start = time.perf_counter_ns()
    async with CommandRegistry() as r:
        r.register("direct", direct)
        r.register("thread", cpu)
        r.register("process", cpu, execution=ExecutionMode.PROCESS)
        c = r.container
        c.register_factory(int, lambda: 3)
        c.register(str, nested)
        for scope in Scope:
            c.register(object, object, name=scope.value, scope=scope)
        print(
            "setup_us",
            (time.perf_counter_ns() - start) / 1000,
            "peak_bytes",
            tracemalloc.get_traced_memory()[1],
        )
        tracemalloc.stop()
        await sample("baseline", lambda: direct(500))
        async with c.invocation():
            for scope in Scope:

                async def resolve(label: str = scope.value) -> object:
                    """Bind the lifetime label outside the timed resolution."""
                    return await c.resolve(object, name=label)

                await sample(scope.value, resolve)
            await sample("nested", lambda: c.resolve(str))

        async def dispatch(method: str = "direct") -> None:
            """Include envelope parsing and result conversion in each sample."""
            result = await r.dispatch(
                {"method": method, "result_id": 1, "error_id": 2, "args": {"value": 500}}
            )
            if not result.ok or result.data != expected:
                raise RuntimeError(result.data)

        expected = cpu(500)
        await sample("async", dispatch)
        await sample("thread", lambda: dispatch("thread"))
        await sample("process", lambda: dispatch("process"), 10)
        reply = await r.dispatch(
            InvokeRequest(method="direct", result_id=1, error_id=2, args={"value": 500})
        )

        async def encode_json() -> str:
            """Serialize the same response as the binary benchmark."""
            return json.dumps(reply.model_dump(mode="json"))

        async def encode_binary() -> bytes:
            """Return the complete MessagePack envelope."""
            return reply.to_bytes()

        await sample("json", encode_json)
        await sample("msgpack", encode_binary)

        async def batch(limit: int) -> None:
            """Model host admission control at two capacity settings."""
            limiter = anyio.CapacityLimiter(limit)

            async def submit() -> None:
                """Await capacity before submitting thread work."""
                async with limiter:
                    await dispatch("thread")

            async with anyio.create_task_group() as group:
                for _ in range(16):
                    group.start_soon(submit)

        await sample("batch16_capacity16", lambda: batch(16), 10)
        await sample("batch16_capacity2", lambda: batch(2), 10)


if __name__ == "__main__":
    anyio.run(main)
