"""Fall back to a local help index when a remote search stalls.

Run: uv run python examples/search/main.py

ExecutionEngine gives a cooperative async lookup a deadline. An AnyIO event
represents a remote source that never responds, without using the internet.
Only ExecutionTimeoutError triggers the local fallback: an external cancellation
must still propagate. Reusing the engine for the second lookup demonstrates
that the timed-out job released its slot. This does not forcibly kill threads.
"""

import json

import anyio

from fastinvoke import ExecutionEngine, ExecutionMode, ExecutionTimeoutError


async def remote(term: str) -> str:
    await anyio.Event().wait()
    return term


async def local(term: str) -> str:
    return {"help": "manual"}[term]


async def main() -> None:
    engine = ExecutionEngine(max_workers=1, max_queue=0, timeout=0.2)
    args = {"term": "help"}
    try:
        try:
            await engine.run(remote, args, ExecutionMode.ASYNC)
        except ExecutionTimeoutError:
            value = await engine.run(local, args, ExecutionMode.ASYNC)
            print(json.dumps({"timeout": True, "recovered": value}))
        else:
            raise RuntimeError("Expected a deadline")
    finally:
        await engine.aclose()


if __name__ == "__main__":
    anyio.run(main)
