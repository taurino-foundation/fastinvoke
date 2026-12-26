"""Publish a build report and record a failed automation job.

Run: uv run python examples/automation/main.py

Two local jobs use one dispatcher. A before hook records the command name,
not its arguments. The after hook observes a response snapshot and keeps
failure accounting outside business logic. map_error converts a private storage
failure into a public message. The example verifies that the internal detail
never reaches the caller. A list stands in for a real deployment destination.
"""

import json

import anyio

from fastinvoke import CommandErrorCode, CommandException, CommandRegistry, InvokeRequest


async def main() -> None:
    started = []
    failed = []
    published = []
    async with CommandRegistry() as jobs:
        jobs.map_error(
            OSError,
            lambda _: CommandException(CommandErrorCode.EXECUTION_ERROR, "Storage unavailable"),
        )

        @jobs.before
        async def record(method, args):
            started.append(method)

        @jobs.after
        async def audit(method, args, response):
            if not response["ok"]:
                failed.append(method)

        @jobs.command()
        async def publish():
            published.append("report")

        @jobs.command()
        async def backup():
            raise OSError("private storage diagnostics")

        for i, name in enumerate(("publish", "backup")):
            response = await jobs.dispatch(
                InvokeRequest(method=name, result_id=2 * i + 1, error_id=2 * i + 2)
            )
            if name == "backup" and (
                response.ok
                or response.data["message"] != "Storage unavailable"
                or "private" in str(response.data)
            ):
                raise RuntimeError("Error mapping failed")
    if started != ["publish", "backup"]:
        raise RuntimeError("Missing audit entries")
    print(json.dumps({"published": published, "failed": failed}))


if __name__ == "__main__":
    anyio.run(main)
