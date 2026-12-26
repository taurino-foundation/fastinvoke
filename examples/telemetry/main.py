"""Process a binary sensor packet without a network server.

Run: uv run python examples/telemetry/main.py

MessagePack carries station readings. The adapter decodes a bounded sample,
then InvokeRequest validates the envelope separately from typed command
arguments. InvokeResponse.to_bytes encodes the result without callback IDs;
the adapter pairs the appropriate ID with it. A loopback reader checks the
correlation and prints the mean. This demonstrates framing, not authentication
or a full decoder policy for hostile traffic.
"""

import json
from statistics import mean
from typing import Literal

import anyio
import msgpack

from fastinvoke import CommandErrorCode, CommandException, CommandRegistry, InvokeRequest


async def main() -> None:
    packet = msgpack.packb(
        {
            "method": "aggregate",
            "args": {"station": "north", "samples": [20, 23]},
            "result_id": 7,
            "error_id": 8,
        },
        use_bin_type=True,
    )
    if len(packet) > 4096:
        raise ValueError("Packet too large")
    request = InvokeRequest.from_any(msgpack.unpackb(packet, raw=False, max_array_len=64))
    async with CommandRegistry() as app:

        @app.command()
        async def aggregate(station: Literal["north", "south"], samples: list[float]) -> dict:
            if not samples:
                raise CommandException(CommandErrorCode.INVALID_PARAMS, "Missing readings")
            return {"station": station, "mean": mean(samples)}

        response = await app.dispatch(request)
        try:
            callback = request.result_id if response.ok else request.error_id
            frame = msgpack.packb([callback, response.to_bytes()], use_bin_type=True)
        finally:
            await response.run_background()
    received, body = msgpack.unpackb(frame, raw=False)
    reply = msgpack.unpackb(body, raw=False)
    if received != 7 or not reply["ok"]:
        raise RuntimeError("Telemetry request failed")
    print(json.dumps(reply["data"]))


if __name__ == "__main__":
    anyio.run(main)
