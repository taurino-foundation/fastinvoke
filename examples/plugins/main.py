"""Build a command palette for a local publishing tool.

Run: uv run python examples/plugins/main.py

The host registers an explicitly trusted formatter under a public command
name. list_commands and describe supply field names to a simple form builder
without calling the plugin. The form then dispatches one sample title through
the same registry. In a real UI expose only reviewed metadata: descriptions can
contain internal defaults. Never import arbitrary modules named by a client.
"""

import json
import re

import anyio

from fastinvoke import CommandRegistry, InvokeRequest


def format_slug(title: str) -> str:
    return re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")


async def main() -> None:
    async with CommandRegistry() as palette:
        palette.register("slug", format_slug)
        commands = palette.list_commands()
        params = palette.describe()["slug"]["params"]
        form = {"title": "Fast Invoke!"}
        reply = await palette.dispatch(
            InvokeRequest(method="slug", result_id=1, error_id=2, args=form)
        )
        if not reply.ok:
            raise RuntimeError(reply.data)
        print(json.dumps({"commands": commands, "params": params, "value": reply.data}))


if __name__ == "__main__":
    anyio.run(main)
