"""Dispatch your first typed command without a server.

Run: uv run python examples/basic/ping.py

The decorator makes ping available by name. InvokeRequest separates its count
from the two reply IDs a transport would use. dispatch validates arguments and
returns the same response envelope a real host would send. Draining in finally
keeps the host correct even if the command later adds background work."""

import anyio

from fastinvoke import CommandRegistry, InvokeRequest


async def main() -> None:
    """Let the host choose the event loop and own the registry lifetime."""
    async with CommandRegistry() as registry:

        @registry.command()
        async def ping(count: int = 1) -> str:
            """Return a short response for each requested ping."""
            return "pong" * count

        req = InvokeRequest(method="ping", result_id=1, error_id=2, args={"count": 2})
        reply = await registry.dispatch(req)
        try:
            if not reply.ok or reply.data != "pongpong":
                raise RuntimeError("Unexpected response")
            print(reply.model_dump(mode="json"))
        finally:
            await reply.run_background()


if __name__ == "__main__":
    anyio.run(main)
