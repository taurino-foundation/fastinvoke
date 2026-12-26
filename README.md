# ![FastInvoke — Command dispatch, dependency injection, async execution and parallel workers](.github/splash.png)

FastInvoke is an independently designed, typed Python library for transport-neutral command invocation and dependency resolution. The distribution and import package are both named `fastinvoke`.

Alpha, not published. Start with `uv sync --locked` and `uv run python examples/basic/ping.py`.

```python
import anyio
from fastinvoke import CommandRegistry


async def main():
    async with CommandRegistry() as registry:

        @registry.command()
        async def double(value: int) -> int:
            return 2 * value

        reply = await registry.dispatch(
            {"method": "double", "result_id": 1, "error_id": 2, "args": {"value": 21}}
        )
        try:
            print(reply.model_dump(mode="json"))
        finally:
            await reply.run_background()


anyio.run(main)
```

[Commands](docs/api/commands.md) · [Dependencies](docs/api/dependencies.md) · [Execution](docs/api/execution.md) · [Transport and migration](docs/api/transport.md) · [JavaScript](docs/api/javascript.md) · [Architecture comparison](docs/architecture/comparison.md)

Run `uv run python benchmarks/measure.py` for local microbenchmarks. Results are workload-specific, not comparisons with the reference projects.

## Development

Use Python 3.10–3.14 and [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -v
uv run python scripts/check_line_limits.py .
uv build
```

Pydantic v1 is supported only on Python 3.10–3.13; Python 3.14 requires Pydantic v2. Test environments must install one Pydantic major at a time. Trio and uvloop are optional extras where the platform supports them.

## License

Copyright (c) 2026 taurino-foundation. Choose **[MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE)**. Both allow commercial and proprietary use. See [redistribution and third-party notices](LICENSE-STATUS.md) and [contribution terms](CONTRIBUTING.md).

FuncInvoke, Dependency Injector, FastAPI and Starlette were architectural references, not bundled dependencies. The [FastInvoke license](LICENSE) does not grant rights to those projects.
