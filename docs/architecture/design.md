# VegaInvoke Design

## Intent

Build a new, independently implemented, typed, transport-neutral Python command and dependency engine. The package and distribution will be `vegainvoke`; the public base exception will be `VegaInvokeError`. No source, history, symlinks, or runtime/build dependencies will be taken from the four read-only reference checkouts.

## Goals

- Keep dependency resolution usable without a command registry.
- Compile trusted Python signatures once, validate external command arguments separately from injections, and keep the wire protocol independent of HTTP/WebSocket frameworks.
- Provide explicit scopes, provider lifecycle, structured async execution, predictable cleanup, and a unified error contract.
- Publish evidence from tests and benchmarks only for combinations actually run.
- Keep handwritten Python files at or below 300 physical lines, except the allowed `_utils.py`.

## Non-goals

- Reproduce the internals or full feature set of any reference project.
- Publish or reserve a distribution, claim package-name or trademark availability, or select a license without authority.
- Trust external JavaScript payloads to choose dependency names, executor modes, or Python import targets.
- Claim support for platform/backend/version combinations that were not exercised.

## Approaches Considered

1. **Copy or adapt a reference implementation:** rejected because the references are read-only, copying is prohibited, and it would couple VegaInvoke to another project's internal contracts.
2. **Implement every requested subsystem in one monolithic pass:** rejected because protocol, DI, lifecycle, Pydantic compatibility, process pools, and JS error reconstruction have distinct failure modes and need independent verification.
3. **Build an original, modular library in verified increments:** selected. Establish the package, unified errors, DI core, and protocol first; add execution strategies and cross-version adapters behind stable interfaces, with isolated tests and documented support boundaries.

## Architecture Decisions

- `vegainvoke` is the import package and distribution name; `VegaInvokeError` is the error root.
- A container owns singleton instances and provider caches. Invocation-scoped caches belong to an explicit resolution context; transients are not cached. `register_factory()` retains the reference API's singleton caching behavior.
- Explicit `Depends` metadata—not a class annotation alone—selects a dependency. Compile provider/command signatures before hot-path execution; reject unresolved or ambiguous declarations early.
- Async work is hosted by the caller. The library does not start a loop or mutate global asyncio/multiprocessing settings. AnyIO is the portability boundary; process execution is opt-in and has an explicit serialization boundary.
- Canonical requests use `method`, `result_id`, `error_id`, and `args`; legacy aliases are accepted only through a documented migration path and never emitted on serialization. Responses remain `{ok, data}` with safe structured error data.
- A single exception hierarchy owns stable codes and safe serialization. Internal causes remain available for Python chaining but are not exposed by default.
- Reference analyses are documented as comparisons and do not imply source reuse.
- The FuncInvoke checkout's `LICENSE` file was observed to be empty. VegaInvoke will not infer a license grant from it; until the project owner supplies a license, documentation must state that the licensing status is unspecified.

## Comparison Summary

| Topic | Reference pattern | VegaInvoke choice |
|---|---|---|
| FuncInvoke command registry | Registration-time compilation, Pydantic payload model, transport-neutral response; current registry combines registry, DI and dispatch and uses legacy protocol names. | Keep compile-time reflection and response envelope; separate protocol, validation, DI and dispatch; expose canonical names with explicit legacy input support. |
| Dependency Injector | Composable providers, cache/lifetime choices, override stacks, graph traversal and resource adapters; broad provider API and inferred async mode add complexity. | Small typed provider set, explicit async resolve contract, declared graph edges, per-container/per-invocation caches, context-managed overrides and reverse dependency cleanup. |
| FastAPI | Signature/`Annotated` analysis and recursively compiled dependency graphs; validation/schema share Pydantic adapters and are coupled to HTTP/OpenAPI concepts. | Reuse Python typing concepts only; no HTTP stack; keep DI independent of Pydantic and isolate Pydantic v1/v2 handling in a compatibility module. |
| Starlette | AnyIO thread offload, task groups, lifespan contexts, sequential background tasks; background failures after response send cannot rewrite that response. | Use structured AnyIO primitives and explicit ownership; keep post-dispatch errors observable through hooks and don't claim durable background execution. |

## Delivery Sequence

1. Create the project skeleton, metadata, architecture/ADR documentation, license-status notice, and reproducible line-limit check.
2. Implement the shared exceptions, provider primitives, scopes, and standalone dependency container with singleton-`None`, async concurrency, graph validation, and override tests.
3. Add resources and deterministic lifecycle semantics, including invocation lifetime and cancellation cleanup.
4. Add command signature compilation, strict argument validation, canonical/legacy request parsing, safe error responses, and basic serialization tests.
5. Add AnyIO execution adapters, thread/process execution with explicit ownership and serialization contracts, plus backend/platform tests.
6. Add the JavaScript/TypeScript reference adapter, Pydantic v1/v2 matrix, benchmarks, CI, and final documentation once each contract has passing focused tests.

Each increment must stay installable and must identify deferred requirements honestly. No network service, package publication, or mutation of a reference checkout is in scope.
