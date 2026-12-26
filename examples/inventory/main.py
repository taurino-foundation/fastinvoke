"""Reserve warehouse stock in an isolated SQLite database.

Run: uv run python examples/inventory/main.py

The inventory command is synchronous because sqlite3 blocks. THREAD keeps that
work off the host loop. Each call opens and closes its own connection in the
worker rather than sharing a thread-bound handle. Depends supplies a private
path chosen by the host. A conditional UPDATE prevents overselling without a
separate read-then-write race. The failed reservation becomes a public domain
error. A final query confirms the stock did not change; the temporary database
is removed on exit. This is a local example, not a distributed order system.
"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

import anyio
from pydantic import Field

from fastinvoke import (
    CommandErrorCode,
    CommandException,
    CommandRegistry,
    Depends,
    ExecutionMode,
    InvokeRequest,
)


def reserve(db: Annotated[Path, Depends()], units: Annotated[int, Field(gt=0, le=100)]) -> int:
    with closing(sqlite3.connect(db)) as conn, conn:
        update = conn.execute(
            "UPDATE stock SET units=units-? WHERE sku=? AND units>=?", (units, "A", units)
        )
        if update.rowcount != 1:
            raise CommandException(CommandErrorCode.INVALID_PARAMS, "Insufficient stock")
        return conn.execute("SELECT units FROM stock WHERE sku='A'").fetchone()[0]


async def main() -> None:
    with TemporaryDirectory() as temp:
        path = Path(temp) / "stock.db"
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE stock (sku TEXT PRIMARY KEY, units INTEGER)")
            conn.execute("INSERT INTO stock VALUES ('A',5)")
        async with CommandRegistry() as app:
            app.container.register_singleton(Path, path)
            app.register("reserve", reserve, execution=ExecutionMode.THREAD)
            first = await app.dispatch(
                InvokeRequest(method="reserve", result_id=1, error_id=2, args={"units": 2})
            )
            second = await app.dispatch(
                InvokeRequest(method="reserve", result_id=3, error_id=4, args={"units": 4})
            )
        with closing(sqlite3.connect(path)) as conn:
            after = conn.execute("SELECT units FROM stock WHERE sku='A'").fetchone()[0]
        print(
            json.dumps({"remaining": first.data, "rejected": second.data["code"], "after": after})
        )


if __name__ == "__main__":
    anyio.run(main)
