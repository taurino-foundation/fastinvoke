"""Format a time entry from a command-line tool.

Run: uv run python examples/cli/main.py

Pass an optional duration, for example 185. argparse handles the shell syntax;
compile_command builds a reusable validator for Python callers as well. Unlike a
registry, this path needs no method names, callback IDs or transport. The host
must call the function itself after validation. Try -5 to see a rejected input
and a nonzero exit status without exposing the original validation exception.
"""

import argparse
import json
from typing import Annotated, Union

import anyio
from pydantic import Field

from fastinvoke import CommandException, compile_command


def duration(minutes: Annotated[int, Field(ge=0, le=1440)]) -> dict[str, Union[int, str]]:
    hours, leftover = divmod(minutes, 60)
    return {"minutes": minutes, "display": f"{hours}h {leftover:02d}m"}


async def main() -> None:
    parser = argparse.ArgumentParser(description="Format a daily time entry")
    parser.add_argument("minutes", type=int, nargs="?", default=125)
    args = parser.parse_args()
    command = compile_command(duration)
    try:
        values = await command.validate(vars(args), files=None)
    except CommandException:
        parser.error("Enter a duration between 0 and 1440 minutes.")
    print(json.dumps(duration(**values)))


if __name__ == "__main__":
    anyio.run(main)
