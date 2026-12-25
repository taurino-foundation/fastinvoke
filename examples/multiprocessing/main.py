"""Run from the project root: python examples/multiprocessing/main.py."""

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
