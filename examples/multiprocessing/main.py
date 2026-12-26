"""Offload a sum-of-squares calculation to a separate Python process.

Run: uv run python examples/multiprocessing/main.py

ExecutionEngine.run is useful when a trusted batch job needs a worker but no
request envelope. PROCESS isolates CPU work from the host loop. A module-level
function and the main guard let spawned workers import the code safely. Compare
the printed process IDs; a small example does not demonstrate a speedup.
The host closes its engine in finally to release the pool on failure too."""

import os
from typing import Annotated

import anyio
from annotated_doc import Doc

from fastinvoke.execution import ExecutionEngine, ExecutionMode


def squares(
    count: Annotated[int, Doc("Number of squares to add.")],
) -> Annotated[tuple[int, int], Doc("Child PID and sum.")]:
    """Calculate an integer sum in a child process."""
    return os.getpid(), sum(n * n for n in range(count))


async def main() -> None:
    """Own the engine for the lifetime of the host application."""
    engine = ExecutionEngine(max_workers=2)
    try:
        pid, total = await engine.run(squares, {"count": 10000}, ExecutionMode.PROCESS)
        print(f"host={os.getpid()} worker={pid} sum={total}")
    finally:
        await engine.aclose()


if __name__ == "__main__":
    anyio.run(main)
