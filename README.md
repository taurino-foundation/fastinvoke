<p align="center">
  <img src=".github/splash.png" width="100%" alt="FastInvoke — Command dispatch, dependency injection, async execution and parallel workers">
</p>

<p align="center">
  <strong>Turn typed Python functions into commands for a CLI, desktop app or WebSocket client.</strong>
</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="Status: alpha" src="https://img.shields.io/badge/status-alpha-ffce73?style=flat-square&amp;labelColor=18232D"></a>
  <a href="#compatibility"><img alt="Python 3.9–3.14" src="https://img.shields.io/badge/python-3.9%20%E2%80%93%203.14-64f6c2?style=flat-square&amp;labelColor=18232D"></a>
  <a href="#compatibility"><img alt="Pydantic v1 or v2" src="https://img.shields.io/badge/pydantic-v1%20%7C%20v2-72d9ff?style=flat-square&amp;labelColor=18232D"></a>
  <a href="#license"><img alt="License: MIT OR Apache-2.0" src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-64f6c2?style=flat-square&amp;labelColor=18232D"></a>
</p>

<p align="center">
  <a href="#quickstart"><strong>Quickstart</strong></a> &nbsp;·&nbsp;
  <a href="#browser-playground"><strong>Browser playground</strong></a> &nbsp;·&nbsp;
  <a href="examples/README.md">Examples</a> &nbsp;·&nbsp;
  <a href="#documentation">API guides</a> &nbsp;·&nbsp;
  <a href="docs/adr/README.md">Architecture</a>
</p>

## Quickstart

FastInvoke validates the caller’s arguments, injects services and runs the handler. Your application chooses the transport and decides which commands to expose. You can try it without starting a server.

**Alpha · Run from source.** From the repository root, use [uv](https://docs.astral.sh/uv/) to install the locked dependencies and run the [ping example](examples/basic/ping.py):

```bash
uv sync --locked
uv run --locked python examples/basic/ping.py
```

```text
{'ok': True, 'data': 'pongpong'}
```

### Your first command

A caller supplies a product code. The host supplies the price list. The `Depends()` marker keeps the catalogue out of the public argument schema.

```python
from typing import Annotated

import anyio
from fastinvoke import CommandRegistry, Depends


async def main():
    async with CommandRegistry() as app:
        app.container.register_singleton(dict, {"book": 2400, "pen": 175})

        @app.command()
        async def price(sku: str, catalogue: Annotated[dict, Depends()]) -> int:
            return catalogue[sku]

        reply = await app.dispatch(
            {"method": "price", "result_id": 1, "error_id": 2, "args": {"sku": "pen"}}
        )
        try:
            print(reply.model_dump(mode="json"))  # {'ok': True, 'data': 175}
        finally:
            await reply.run_background()


anyio.run(main)
```

The result is in cents. Try adding `"catalogue": {"pen": 1}` to `args`: validation rejects the request before the handler runs. See the [shopping basket example](examples/checkout/main.py) for nested inputs and quantities.

> **Why `finally`?** A response can hold resources for deferred work. Drain it even if sending the reply fails, so those resources can be released.

## JavaScript and TypeScript

The [npm client](packages/fastinvoke/README.md) ships ES modules and TypeScript declarations.
Bind a sender once with `setTransport(send)` or use `createInvoker(send)` per channel.
No transport is preselected. Without a binding, `invoke` rejects with `TRANSPORT_NOT_CONFIGURED`.

```js
import { invoke } from "fastinvoke";

// After the application has registered its sender:
const cents = await invoke("price", { sku: "pen" });
```

## Browser playground

Explore **25 scenarios** in a local React interface. Edit JSON, inspect command schemas, upload a small file and compare the host and worker process IDs. The browser opens a local HTML file and talks directly to Python over WebSocket. No HTTP server or Node.js runtime is needed.

```bash
uv run --locked --with websockets==15.0.1 python -I examples/websocket/server.py
```

Use Python 3.11–3.14. Select **Alle testen** (Run all) in the German interface. A negative test passes when the expected error arrives. Keep the launch URL private: it contains the session key. Stop the listener with `Ctrl+C`.

[Playground setup and troubleshooting →](examples/websocket/README.md)

## Find an example

| I want to… | Start here | What to look for |
| :--- | :--- | :--- |
| Control a desktop window | [Toolbar](examples/desktop/main.py) | Bind a host-owned document to a session. |
| Update a database | [SQLite inventory](examples/inventory/main.py) | Move blocking work off the event loop. |
| Validate incoming files | [CSV preview](examples/csv_import/main.py) | Reject oversized uploads before parsing. |
| Send a receipt after replying | [Notifications](examples/notifications/main.py) | Keep the outbox open until the callback finishes. |
| Handle a burst of jobs | [Batch rendering](examples/batch/main.py) | Reject excess work and retry when capacity returns. |
| Run CPU work in another process | [Process worker](examples/multiprocessing/main.py) | Pass explicit data across the worker boundary. |

[Browse the full cookbook →](examples/README.md) &nbsp;·&nbsp; Run the offline examples with `uv run --locked python examples/check_examples.py`.

## Documentation

| Guide | Questions it answers |
| :--- | :--- |
| [Commands](docs/api/commands.md) | How do annotations, aliases, uploads and schemas work? |
| [Dependency injection](docs/api/dependencies.md) | Which scope owns a service? How can tests override it? |
| [Execution](docs/api/execution.md) | When should I use async, threads or processes? What does a timeout stop? |
| [Transport and migration](docs/api/transport.md) | How do I encode requests, correlate replies and handle older clients? |
| [JavaScript and TypeScript](docs/api/javascript.md) | How do I handle rejected promises, errors and cancellation? |

**Architecture** &nbsp; [Design](docs/architecture/design.md) · [Trade-offs](docs/architecture/comparison.md) · [Decision log](docs/adr/README.md)

## Compatibility

| Python | Pydantic |
| :--- | :--- |
| 3.9 (legacy) | 1.10.21, 1.10.27, 2.12.0, 2.13.5 in CI |
| 3.10–3.13 | v1 or v2 |
| 3.14 | v2 only |

Python and JavaScript are tested independently. On Python 3.9 use `typing.Optional` and
`typing.Union` in runtime-inspected handler annotations. The interactive playground still
requires Python 3.11 or newer.

The npm client is built on Node.js 24 and runtime-tested on Node.js 14, 16, 18, 20, 22,
24 and 26. Node 14 needs `--experimental-abortcontroller`. Legacy checks are for existing
applications; use a maintained runtime for new deployments. See the [CI matrix](.github/workflows/ci.yml).

Install one Pydantic major per environment. See [package metadata](pyproject.toml) for exact version constraints. The host chooses the async backend. Trio and uvloop are optional extras where supported.

<details>
<summary><strong>Development · Checks, tests and packaging</strong></summary>

```bash
uv sync --locked --all-extras
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -v
uv run python scripts/check_line_limits.py .
uv build
```

Run `uv run python benchmarks/measure.py` for local microbenchmarks. Results describe the workload on your machine, not a comparison with other libraries.

[Contribution guide](CONTRIBUTING.md) · [Verification report](docs/verification.md)

</details>

## License

Copyright (c) 2026 taurino-foundation. Choose **[MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE)**. Both permit commercial use. See the [license choice](LICENSE) and [redistribution and third-party notices](LICENSE-STATUS.md).

<p align="right"><a href="#quickstart">Back to quickstart ↑</a></p>
