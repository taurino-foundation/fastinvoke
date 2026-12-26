# FastInvoke examples

Start in the repository root. The twelve cookbook projects below use the local
package, Python's standard library and FastInvoke's normal dependencies. No
service, API keys or extra packages are needed after setup. Run each file
independently. Read its opening docstring for the design decisions and limits.

```sh
uv sync --locked
uv run --locked python examples/basic/ping.py
uv run --locked python examples/cli/main.py 185
uv run --locked python examples/check_examples.py
```

The last command checks the twelve default JSON results in isolated processes.
It exits unsuccessfully if a result differs, a script crashes or a process times out.
To run just one, use `uv run --locked python examples/<folder>/main.py`.

## Which example fits my project?

| Project | FastInvoke feature | What to look for |
| --- | --- | --- |
| [Time-entry CLI](cli/main.py) | `compile_command` | Format minutes; pass `-5` to test rejection. |
| [Desktop toolbar](desktop/main.py) | `bind`, typed context | Zoom changes to 150%; a forged document is rejected. |
| [SQLite warehouse](inventory/main.py) | Named command, `THREAD`, `Depends` | Two reservations against five units leave three. Uses a temporary database. |
| [CSV preview](csv_import/main.py) | `File`, `UploadFile` | Total two delivery rows and reject an oversized upload. |
| [Shopping basket](checkout/main.py) | Nested Pydantic models, camelCase | Compute a quote using server prices; reject zero quantity. |
| [Order receipts](notifications/main.py) | `BackgroundTasks`, `ResourceProvider` | Receipt runs between acknowledgement and resource cleanup. |
| [Reporting tests](reporting/main.py) | Dependency graph, `override` | Substitute a fixture, then recover the original cached service. |
| [Sensor reader](telemetry/main.py) | MessagePack, reply IDs | Decode samples, calculate a mean and correlate a binary reply. |
| [Build automation](automation/main.py) | Hooks and `map_error` | Observe two jobs; keep private failure details out of the response. |
| [Document rendering](batch/main.py) | Capacity limits | Reject a job while busy and resubmit after capacity returns. |
| [Help search](search/main.py) | Async deadline | Fall back to a local index after a stalled lookup. |
| [Plugin palette](plugins/main.py) | `register`, `list_commands`, `describe` | Discover a trusted formatter and invoke it by name. |

## More ways to run FastInvoke

- [First dispatch](basic/ping.py): no transport, just a typed request and response.
- [Named injection](dependency_injection/named.py): choose a read replica in host code.
- [Process worker](multiprocessing/main.py): compare parent and child process IDs.
- [JavaScript](javascript/example.js) and [TypeScript](javascript/example.ts): loopback clients, no Python listener. Run `npm --prefix examples/javascript ci --ignore-scripts` and `npm --prefix examples/javascript run example`.
- [React WebSocket lab](websocket/README.md): a real browser connection to Python with a local HTML file, no HTTP server. Requires Python 3.11–3.14 and the additional WebSocket package. Keep the launch URL private.

The scripts model application boundaries, not complete production systems. They
use local samples instead of sending email, charging customers or deploying jobs.
