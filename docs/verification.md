# FastInvoke 0.1.0 — technical verification report

Local Windows 11 alpha build, 25 December 2026. Project root: `fastinvoke/`. The absolute path is supplied privately in chat only. No package publication, name reservation, push or merge. The new name has not been cleared for publication. Subsequent license decision: MIT OR Apache-2.0 (see `LICENSE`).

## Findings

The library registers typed functions, separates payload, files and trusted injections, and dispatches without a transport server. Async handlers run on the host. Blocking handlers use threads by default. A process requires explicit opt-in and an importable handler. A real Windows spawn example returned host PID 1964 and worker PID 3408, sum 333283335000. The basic example and the wheel smoke test returned `{'ok': True, 'data': 'pongpong'}`. Named injection returned `replica`.

| Read-only reference | Adopted idea | Deliberate difference |
|---|---|---|
| FuncInvoke | Registry, file separation, hooks, command codes | Explicit ownership and versioned graph compilation |
| Dependency Injector | Providers, contextual overrides, resource lifetime | Typed keys, awaitable interface, no implicit async-mode discovery |
| FastAPI | Type-driven field schemas and Annotated metadata | No HTTP layer; two native Pydantic paths |
| Starlette | Host-owned lifespan and ordered background work | Explicit adapter drain instead of ASGI send lifecycle |

See `architecture/comparison.md` and `adr/0001-boundaries.md` for evidence and trade-offs. Git status was clean in all four before and after the implementation (main, master, master and main respectively). No reference dependency appeared in project metadata, the lockfile or the universal all-groups dependency tree. No reference code is required to build or run the package.

## Verification matrix

Each marked combination ran in its own virtual environment with `python -I -m pytest -q -p no:cacheprovider`. Versions were verified via package inventory. Every tested combination passed 185 tests and skipped exactly two Windows-inapplicable cases (uvloop and forkserver). No Pydantic v1 environment contained pydantic-core.

| CPython | 1.10.21 | 1.10.27 | 2.12.0 | 2.14.4 |
|---|---|---|---|---|
| 3.10.22 | pass | pass | pass | pass |
| 3.11.17 | pass | pass | pass | pass |
| 3.12.15 | pass | pass | pass | pass |
| 3.13.16 | pass | pass | pass | pass |
| 3.14.7 | unsupported | unsupported | pass | pass |

Reproduce a cell with `uv venv --python 3.13 .venv-cell` and `uv pip install --python .venv-cell/Scripts/python.exe -e . --group test 'pydantic==1.10.21'`. Use the cell interpreter for pytest, not a sync operation that replaces the selected major. Use `bin/python` on Linux. Model coercion, error text and JSON schemas can differ by native major. Do not mix v1 and v2 model types in a handler.

* Coverage: **97.3%** combined statement/branch metric, 1822 statements, 29 missed, 554 branches, 34 partial branches. Two full independent coverage runs: 3.13.16 + 1.10.21 and 3.14.7 + 2.14.4. Combine those two data files only; otherwise historical counters can distort the result. The threshold is 95% across compatibility paths, not a per-module claim. See `.github/workflows/ci.yml` for commands.
* Ruff lint and formatting passed. Pyright with the project interpreter: zero errors and warnings. Longest Python file: `command_registry.py`, 276 physical lines. `scripts/check_line_limits.py` checks Python and JS/TS sources, excluding generated directories. Only `src/fastinvoke/_utils.py` is permitted to exceed 300 lines; it was not needed.
* AnyIO asyncio and Trio, native asyncio cancellation, thread capacity, startup failures, crashes and real spawn were exercised. Strict TypeScript compilation, eight Node 24.22.3 tests and both examples passed. The Windows host did not exercise Linux, uvloop, forkserver, a live browser, a WebView or hosted CI.
* Wheel and sdist built using uv. The wheel passed archive verification and was installed into a separate CPython 3.11.17 environment. The build tool warned about a project-local cache; the inspected sdist contained package code and metadata, not the cache. Use the full project archive for tests, CI and examples.

## Performance observations

`uv run python benchmarks/measure.py`, Windows 11, eight logical CPUs, Python 3.14.7, AnyIO 4.16.0, asyncio, Pydantic 2.14.4. A single local run, microseconds, warm median excludes the first call. Setup with allocation tracing: 26016.5 µs, peak traced allocations 185037 bytes, not total process RSS.

| Operation | First µs | Warm µs | Warm samples |
|---|---:|---:|---:|
| Direct local coroutine, 500 squares | 88.30 | 74.15 | 100 |
| Singleton | 1047.90 | 22.75 | 100 |
| Invocation | 807.30 | 22.20 | 100 |
| Transient | 481.80 | 37.85 | 100 |
| Nested dependency | 614.00 | 40.70 | 100 |
| Full async dispatch | 1524.60 | 342.35 | 100 |
| Thread dispatch | 4383.00 | 1455.65 | 100 |
| Spawn process dispatch | 1492115.90 | 3552.15 | 10 |
| JSON | 62.10 | 10.70 | 100 |
| MessagePack | 116.30 | 8.40 | 100 |
| 16 thread calls, host capacity 16 | 40439.20 | 18610.35 | 10 |
| 16 thread calls, host capacity 2 | 39631.40 | 23630.75 | 10 |

The small arithmetic job does not amortize IPC. Reuse pools and batch larger work before considering more workers. Profile validation, context copying and queue waits on real payloads before changing the compiler. These are internal baselines, not performance claims against the four references.

## Contracts and limitations

Change imports to `fastinvoke`. There is no shadow `funcinvoke` package. Use `CommandRegistry.command`, `register`, `bind`, `before`, `after`, `describe` and `dispatch`; configure `ExecutionEngine` and `ExecutionStrategy` in Python. Shared engines and containers are borrowed: drain all registries before closing the shared owner. Keep loop-affine resources on one backend. Process executors and worker initializers are for trusted application data, never for network pickle. Process handlers cannot directly receive host injections. A timed-out process may keep running; thread cleanup in the registry waits for actual worker exit, even beyond the deadline. Custom strategies own their cancellation semantics.

`DependencyContainer` works independently. Use registered types, optional names and `Annotated[T, Depends(...)]`. `validate` and `traverse` inspect the graph; `invocation` bounds the per-call cache. Conflicting markers, cycles and captive lifetimes are rejected. Only detach a successful invocation when its owner will call `aclose`. The transport must call `await response.run_background()` in `finally` and own uploads until then. Work is ordered and not durable. See `api/dependencies.md`, `api/commands.md` and `api/execution.md`.

The error base is `FastInvokeError`; command, dependency, execution, worker, lifecycle, registration and serialization subclasses distinguish boundaries. `CommandException(code, message, details)` retains legacy codes. Use `map_error` for intentional public messages. Do not expose secrets in public errors. Unknown failures use generic messages. Cancellation is not a normal response. The canonical request is `{method,result_id,error_id,args,options?}`. Legacy `{cmd,callback,error,payload}` names normalize on input only. Reject duplicate spellings; never choose services from request keys. For `{ok:false,data:{name,code,message,details,cause?,errors?}}`, the adapter reconstructs allowlisted errors for Promise rejection. Example with an initialized invoker:

```js
invoke('ping', {count: 2}).then(console.log).catch(error => {
  if (error instanceof AggregateError) console.warn(error.errors.length);
  else console.warn(error.code);
});
```

See `api/transport.md` and `api/javascript.md` for callback ownership, native causes and runtime guards. No remote stack is needed. A timeout does not reverse application side effects.

## Project inventory

All paths below are new relative to the original sibling checkouts. Brace groups enumerate files, not wildcards. Local environments, build output, scratch files, private task notes and Git internals are excluded.

```text
.github/workflows/ci.yml
.gitignore  .python-version  CHANGELOG.md  LICENSE  LICENSE-MIT  LICENSE-APACHE  LICENSE.spdx  LICENSE-STATUS.md  CONTRIBUTING.md  README.md  pyproject.toml  uv.lock
benchmarks/measure.py
scripts/check_line_limits.py
docs/verification.md
docs/adr/0001-boundaries.md
docs/api/{commands,dependencies,execution,javascript,transport}.md
docs/architecture/{comparison,design}.md
docs/superpowers/plans/2026-12-25-fastinvoke.md
examples/basic/ping.py
examples/dependency_injection/named.py
examples/multiprocessing/main.py
examples/javascript/{.gitignore,errors.ts,example.js,example.ts,invoke.test.js,invoke.ts,package-lock.json,package.json,tsconfig.json,wire.ts}
src/fastinvoke/py.typed
src/fastinvoke/{__init__,_compat,_dispatch,background,command_registry,commands,concurrency,datastructures,errors,protocol,validation}.py
src/fastinvoke/dependencies/{__init__,container,graph,markers,providers,registrations,resolver,resources,scopes}.py
src/fastinvoke/exceptions/{__init__,base,command,dependency,execution}.py
src/fastinvoke/execution/{__init__,_engine,_policy,_worker}.py
tests/concurrency/test_{dispatch_lifetime,execution,provider_singleton,resolution_races,resource_cancellation}.py
tests/integration/test_{dispatch,host,platform,registry_contract,resource_lifecycle,wire_names,workers}.py
tests/unit/test_{boundary,commands,compatibility,dependency_errors,dependency_graph,exceptions,line_limit_checker,protocol,providers,public_api,resolution,scopes,upload,worker_codec}.py
```
