"""Route desktop toolbar actions to a host-owned document.

Run: uv run python examples/desktop/main.py

A window sends only a zoom level. bind associates one document with the registry
for this window; its type identifies the injected parameter. No global current
window or client-supplied document ID is needed. The second call tries to replace
the document and must fail without changing its zoom. The async handler runs on
the host loop. A real GUI must also respect its toolkit's thread rules.
"""

import json
from dataclasses import dataclass
from typing import Annotated

import anyio
from pydantic import Field

from fastinvoke import CommandRegistry, InvokeRequest


@dataclass
class Document:
    zoom: int = 100


async def main() -> None:
    current = Document()
    async with CommandRegistry(context_type=Document) as app:
        app.bind(current)

        @app.command()
        async def resize(document: Document, percent: Annotated[int, Field(ge=25, le=400)]) -> int:
            document.zoom = percent
            return document.zoom

        ok = await app.dispatch(
            InvokeRequest(method="resize", result_id=1, error_id=2, args={"percent": 150})
        )
        if not ok.ok:
            raise RuntimeError(ok.data)
        blocked = await app.dispatch(
            InvokeRequest(
                method="resize", result_id=3, error_id=4, args={"percent": 50, "document": {}}
            )
        )
        print(json.dumps({"zoom": current.zoom, "spoof": blocked.data["code"]}))


if __name__ == "__main__":
    anyio.run(main)
