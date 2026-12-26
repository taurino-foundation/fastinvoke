"""Apply backpressure to a single-slot document renderer.

Run: uv run python examples/batch/main.py

A renderer can process one document at a time and has no waiting room. The
first job holds the slot until the host explicitly releases it. ExecutionEngine
rejects a second call with CapacityExceededError; the caller resubmits only
after the first finishes. Events make this deterministic without guessing
sleep durations. There is no automatic retry or persistent work queue.
"""

import json

import anyio

from fastinvoke import CapacityExceededError, ExecutionEngine, ExecutionMode


async def main() -> None:
    engine = ExecutionEngine(max_workers=1, max_queue=0)
    entered = anyio.Event()
    release = anyio.Event()
    completed = []
    busy = False

    async def render(page: int) -> None:
        entered.set()
        await release.wait()
        completed.append(page)

    async def submit(page: int) -> None:
        await engine.run(render, {"page": page}, ExecutionMode.ASYNC)

    try:
        async with anyio.create_task_group() as group:
            group.start_soon(submit, 1)
            await entered.wait()
            try:
                await submit(2)
            except CapacityExceededError:
                busy = True
            finally:
                release.set()
        if busy:
            await submit(2)
        print(json.dumps({"busy": busy, "completed": completed}))
    finally:
        await engine.aclose()


if __name__ == "__main__":
    anyio.run(main)
