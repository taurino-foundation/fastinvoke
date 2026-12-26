"""Send an order receipt after acknowledging an order.

Run: uv run python examples/notifications/main.py

BackgroundTasks separates the immediate acknowledgement from deferred work.
ResourceProvider keeps an invocation-owned outbox open until the host drains
the response in finally, even if sending the acknowledgement fails. The trace
shows the actual order. This example writes to a buffer, not an email service.
Use a durable queue when receipts must survive a process crash.
"""

import json
from collections.abc import Iterator
from io import StringIO
from typing import Annotated

import anyio

from fastinvoke import (
    BackgroundTasks,
    CommandRegistry,
    Depends,
    InvokeRequest,
    ResourceProvider,
    Scope,
)


async def main() -> None:
    events = []

    def outbox() -> Iterator[StringIO]:
        with StringIO() as buffer:
            try:
                yield buffer
            finally:
                events.append(buffer.getvalue())
        events.append("closed")

    async with CommandRegistry() as app:
        app.container.register(StringIO, ResourceProvider(outbox), scope=Scope.INVOCATION)

        @app.command()
        async def confirm(
            order: int, tasks: BackgroundTasks, mail: Annotated[StringIO, Depends()]
        ) -> str:
            tasks.add_task(mail.write, f"receipt:{order}")
            return "accepted"

        reply = await app.dispatch(
            InvokeRequest(method="confirm", result_id=1, error_id=2, args={"order": 42})
        )
        try:
            events.append(reply.data)
        finally:
            await reply.run_background()
    print(json.dumps(events))


if __name__ == "__main__":
    anyio.run(main)
