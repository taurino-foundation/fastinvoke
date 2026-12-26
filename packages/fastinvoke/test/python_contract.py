"""Exercise the JavaScript package against live registry calls without a network adapter."""

import json
import shutil
from pathlib import Path

import anyio
from anyio.streams.buffered import BufferedByteReceiveStream

from fastinvoke import CommandRegistry


async def main() -> None:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required for this check.")
    async with CommandRegistry() as app:

        @app.command()
        async def double(value: int) -> int:
            return value * 2

        path = Path(__file__).with_name("contract.mjs")
        async with await anyio.open_process([node, str(path)]) as child:
            if child.stdout is None or child.stdin is None:
                raise RuntimeError("Node streams unavailable.")
            requests = BufferedByteReceiveStream(child.stdout)
            with anyio.fail_after(10):
                for _ in range(2):
                    request = json.loads(await requests.receive_until(b"\n", 4096))
                    result = await app.dispatch(request)
                    try:
                        frame = json.dumps(result.model_dump(mode="json")) + "\n"
                        await child.stdin.send(frame.encode())
                    finally:
                        await result.run_background()
                await child.stdin.aclose()
                if await child.wait():
                    if child.stderr is None:
                        raise RuntimeError("Node contract check failed.")
                    raise RuntimeError((await child.stderr.receive()).decode())
    print("JS -> Python -> JS: success and validation rejection passed")


if __name__ == "__main__":
    anyio.run(main)
