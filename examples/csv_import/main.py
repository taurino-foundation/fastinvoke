"""Preview a warehouse delivery before importing a CSV.

Run: uv run python examples/csv_import/main.py

The host wraps in-memory bytes as UploadFile and supplies the stream through
files, never through JSON or a client path. File caps the actual upload before
parsing. A small bytes parameter is convenient for this bounded preview; larger
imports should process a stream incrementally. The parser separately validates
headers and positive quantities. The second sample exceeds the byte limit.
No database writes or user-selected filesystem paths are involved.
"""

import csv
import json
from io import BytesIO, StringIO
from typing import Annotated

import anyio

from fastinvoke import (
    CommandErrorCode,
    CommandException,
    CommandRegistry,
    File,
    InvokeRequest,
    UploadFile,
)


def preview(sheet: Annotated[bytes, File(max_bytes=1024)]) -> dict[str, int]:
    try:
        rows = csv.reader(StringIO(sheet.decode("utf-8-sig"), newline=""), strict=True)
        if next(rows, None) != ["sku", "units"]:
            raise ValueError
        count = total = 0
        for sku, raw in rows:
            if not sku.strip() or not raw.isdecimal() or int(raw) < 1:
                raise ValueError
            count += 1
            total += int(raw)
            if total > 1_000_000:
                raise ValueError
        return {"rows": count, "units": total}
    except (ValueError, csv.Error) as exc:
        raise CommandException(CommandErrorCode.INVALID_PARAMS, "Invalid delivery sheet") from exc


async def main() -> None:
    async with CommandRegistry() as app:
        app.register("preview", preview)
        samples = [b"sku,units\nA,7\nB,5\n", b"x" * 1025]
        replies = []
        for i, data in enumerate(samples):
            async with UploadFile(BytesIO(data), size=len(data)) as upload:
                req = InvokeRequest(method="preview", result_id=i * 2 + 1, error_id=i * 2 + 2)
                replies.append(await app.dispatch(req, files={"sheet": upload}))
        print(json.dumps({**replies[0].data, "oversize": replies[1].data["code"]}))


if __name__ == "__main__":
    anyio.run(main)
