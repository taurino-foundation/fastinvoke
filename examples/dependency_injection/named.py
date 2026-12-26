"""Choose a read replica in trusted application configuration.

Run: uv run python examples/dependency_injection/named.py

register_singleton keeps the host's label available across calls. A named
Depends marker distinguishes this reader from other services of the same type.
No database is contacted: the command returns a label to make binding visible.
The caller supplies neither a service name nor a live connection."""

from typing import Annotated

import anyio

from fastinvoke import CommandRegistry, Depends


async def main() -> None:
    """Resolve an explicit key, never a service chosen from external arguments."""
    async with CommandRegistry() as registry:
        registry.container.register_singleton(str, "replica", name="reader")

        @registry.command()
        async def source(store: Annotated[str, Depends("reader")]) -> str:
            """Return a public label, not a connection object."""
            return store

        reply = await registry.dispatch({"method": "source", "result_id": 3, "error_id": 4})
        if not reply.ok or reply.data != "replica":
            raise RuntimeError("Unexpected injection")
        print(reply.data)


if __name__ == "__main__":
    anyio.run(main)
