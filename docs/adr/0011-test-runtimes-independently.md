# ADR 0011: Test host and client runtimes independently

## Status

Accepted · Recorded 2026-12-26. Extends [ADR 0009](0009-keep-npm-client-transport-neutral.md).

## Context

Python and Node release dates do not define protocol compatibility. A legacy host may
serve a modern client and a modern compiler may produce modules for older clients.

## Decision

Run Python tests with each selected Pydantic pin on Windows and Linux. Replace the
2.14.4 pin with 2.13.5 on Python 3.9 and omit Pydantic 1 on Python 3.14. Use regular
dataclasses on 3.9 when slots are unavailable. Build one npm package on Node 24, then
run the same dependency-free contract checks on Node 14, 16, 18, 20, 22, 24 and 26.

## Alternatives

Pairing releases by year would miss independent upgrades. Running current TypeScript
and test tooling on old engines would test the tooling rather than the shipped SDK.

## Consequences

Node 14 requires its experimental AbortController flag. Legacy versions are compatibility
targets, not recommendations for production. The browser lab retains a separate minimum.
Revisit when a dependency drops support for an entire tested family.

## Evidence

[Workflow](../../.github/workflows/ci.yml) · [SDK check](../../packages/fastinvoke/test/runtime.mjs)
