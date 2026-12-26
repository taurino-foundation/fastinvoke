# FastInvoke Implementation Plan

> **For agentic workers:** Use `superpowers:executing-plans` to implement this plan task-by-task. Each task ends with a focused test or explicit verification.

**Goal:** Build an original, installable async-first Python command/dependency library named FastInvoke, with the user-requested protocol, lifecycle, and execution contracts delivered in verifiable increments.

**Architecture:** Keep dependencies, exceptions, protocol models, registry compilation, and execution strategies in separate modules. Compile trusted signatures at registration, use explicit DI markers and scoped caches, and make the host own event loops and executors.

**Tech Stack:** Python 3.10–3.14, AnyIO, Pydantic v1 or v2 (one major per environment), annotated-doc, msgpack, uv, pytest, Ruff, Pyright.

**Spec:** `docs/architecture/design.md` plus the user's supplied FastInvoke requirements.

## Global Constraints

- Support Python 3.10–3.14.
- Every handwritten Python file is at most 300 physical lines, except `src/fastinvoke/_utils.py`.
- The four named reference repositories are read-only and are never imported, installed, copied, symlinked, or used as project dependencies.
- Pydantic v1 support is limited to Python 3.10–3.13; Python 3.14 uses Pydantic v2; do not install both majors together.
- Keep the core transportunabhängig and do not add HTTP/WebSocket frameworks.
- Do not start or reconfigure global event loops or multiprocessing start methods.
- Do not publish or reserve package names. Do not invent licensing rights; see `LICENSE` for the owner-approved terms.
- Canonical protocol fields are `method`, `result_id`, `error_id`, and `args`; responses retain `{ok, data}`.

## Review Focus

- Registering `None` must resolve as a cached value, not as a missing provider; pin in the dependency-container tests.
- Dependency cycles must fail before waiting on a per-provider initialization lock; pin in graph-validation tests.
- Invocation-scoped values must not leak between concurrent commands or containers; pin in resolver isolation tests.
- External cancellation must propagate unchanged while owned timeouts are typed; pin in execution tests.
- Untrusted or non-JSON error details must not break serialization or leak causes; pin in protocol serialization tests.

---

### Task 1: Project skeleton and policy checks

**Files:** Create `pyproject.toml`, `.gitignore`, `.python-version`, `README.md`, `CHANGELOG.md`, `LICENSE-STATUS.md`, `.github/workflows/ci.yml`, `scripts/check_line_limits.py`, `src/fastinvoke/__init__.py`, and `src/fastinvoke/py.typed`.

**Interfaces:** Distribution and import name are `fastinvoke`. No reference checkout is used as a dependency. The owner selected MIT OR Apache-2.0 for original FastInvoke material.

- [ ] Configure a src-layout package, uv build backend, test/lint/type tooling, Pydantic version constraints and optional AnyIO/uvloop/Trio extras.
- [ ] Add a script that counts physical lines for handwritten `.py` files and excludes only `src/fastinvoke/_utils.py`.
- [ ] Add CI for line-limit check, Ruff, Pyright, pytest, and build.
- [ ] Verify package discovery and lockfile generation inside the new project only.

### Task 2: Shared exceptions and wire models

**Files:** Create `src/fastinvoke/exceptions/{__init__,base,dependency,command,execution}.py`, `src/fastinvoke/protocol.py`, and `tests/unit/test_exceptions.py`, `tests/unit/test_protocol.py`.

**Interfaces:** `FastInvokeError`; `CommandErrorCode`; compatible `CommandException(code, message, details=None)`; `InvokeErrorData`; strict `InvokeRequest`; `InvokeResponse` with `ok` and `data`.

- [ ] Test common-base inheritance, stable codes, chaining, strict UInt32 IDs, canonical serialization, legacy aliases, and duplicate old/new field rejection.
- [ ] Implement safe JSON-compatible error conversion with bounded causes/details and a conservative fallback.
- [ ] Preserve Pydantic's installed major through a central compatibility boundary.

### Task 3: Providers and scopes

**Files:** Create `src/fastinvoke/dependencies/{__init__,markers,scopes,providers,container}.py` and `tests/unit/test_providers.py`, `tests/unit/test_scopes.py`.

**Interfaces:** `Depends(name=None)`, `Scope` (`SINGLETON`, `INVOCATION`, `TRANSIENT`), generic provider protocol, object/factory/singleton/resource/selector providers, `DependencyContainer.register`, `register_singleton`, `register_factory`, `resolve`, and `clear`.

- [ ] Test lazy sync/async factories, type checking, registered `None`, singleton factory semantics, replacement, and independent containers.
- [ ] Keep provider implementation free of command registry and Pydantic imports.

### Task 4: Compiled dependency graphs and overrides

**Files:** Create `src/fastinvoke/dependencies/resolver.py`, `tests/unit/test_resolution.py`, and `tests/concurrency/test_resolution_races.py`.

**Interfaces:** A compiled provider graph with `validate()`, `traverse()`, and async resolution in an explicit invocation context; context-managed nested overrides.

- [ ] Test recursive `Annotated[T, Depends(...)]`, named keys, missing nodes, cycles, scope violations, concurrent singleton initialization, cancellation/retry, and nested override reset.
- [ ] Ensure cycle checks happen before awaiting provider locks and no global lock serializes unrelated providers.

### Task 5: Resource lifecycle

**Files:** Create `src/fastinvoke/dependencies/resources.py`, `tests/integration/test_resource_lifecycle.py`, and `tests/concurrency/test_resource_cancellation.py`.

**Interfaces:** Container `aclose()`, async context management, synchronous `close()` for sync-only resources, and explicit invocation-scope cleanup.

- [ ] Test sync/async context managers and generator resources, partial initialization cleanup, reverse dependency shutdown, cancellation, repeated close, and cleanup error chaining.
- [ ] Document ownership and background-task lifetime; never silently drop async cleanup from `close()`.

### Task 6: Command registry and validation

**Files:** Create `src/fastinvoke/command_registry.py`, `src/fastinvoke/commands.py`, `src/fastinvoke/validation.py`, `tests/unit/test_registry.py`, `tests/unit/test_validation.py`, and `tests/integration/test_dispatch.py`.

**Interfaces:** Generic command decorator preserving handler typing; registration-time signature compilation; async `dispatch()`; separate payload and injection inputs; `describe()`/schema metadata; hooks and `BackgroundTasks`.

- [ ] Test strict command parameters, injected-field protection, defaults/Optional/None, aliases, Pydantic models, context, files if supported, result serialization, and legacy request migration.
- [ ] Keep reflection out of repeated dispatch; don't initialize providers while describing schemas.

### Task 7: Execution strategies and background work

**Files:** Create `src/fastinvoke/execution/{__init__,base,asyncio,threads,processes}.py`, `src/fastinvoke/background.py`, and `tests/concurrency/test_execution.py`, `tests/integration/test_process_execution.py`.

**Interfaces:** Explicit execution mode/strategy protocol, AnyIO thread offload with limits, process-pool adapter accepting caller context/executor, typed worker errors, and ordered shutdown.

- [ ] Test asyncio and AnyIO asyncio/Trio separately, supported uvloop separately, thread context propagation and limits, real process IDs under spawn, serialization failures, worker crashes, and shutdown.
- [ ] Treat cancellation honestly: cancelling a waiter does not imply a running thread/process job stopped.

### Task 8: JavaScript/TypeScript error adapter

**Files:** Create `examples/javascript/invoke.ts`, `examples/javascript/package.json`, `examples/javascript/tsconfig.json`, and `tests/javascript/` only if a JS runtime is available.

**Interfaces:** Validated request/response unions, allowlisted Error factories, concrete FastInvoke-compatible Error subclasses, bounded `cause`/`AggregateError`, Promise callback lifecycle and callback cleanup.

- [ ] Test malformed and unknown wire data, `instanceof`, native `cause`, grouped errors, timeout/abort/double response behavior, and strict TypeScript `unknown` catches.
- [ ] Keep JS tooling optional for Python-core installation.

### Task 9: Documentation, matrix, benchmarks, and final verification

**Files:** Create `docs/architecture/comparison.md`, `docs/architecture/api.md`, `docs/adr/0001-*.md`, `benchmarks/`, and expand CI workflows and README.

- [ ] Document all four reference comparisons and cite concrete local paths/functions without copying source.
- [ ] Add reproducible internal benchmarks for cold/warm dispatch, dependency scopes/graphs, serialization, backpressure, thread, and process runs; record environment and avoid unsupported competitor claims.
- [ ] Run Ruff check/format, Pyright, unit/integration/concurrency suites, coverage, line-limit check, `uv build`, dependency-tree audit, and separate Pydantic v1/v2 environments where available.
- [ ] Recheck all four reference checkout states and report unavailable combinations accurately.
