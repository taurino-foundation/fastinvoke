# ADR 0007: Keep process serialization private to trusted workers

## Status

Adopted in code · Recorded 2026-12-26

Retrospective clarification of [ADR 0001](0001-boundaries.md), not a replacement.

## Context

The process pool must transport Python callables and values. The client protocol accepts
external data and must not deserialize arbitrary Python objects.

## Decision

Select process execution only in host configuration. Limit process commands to explicit data
and keep pickle inside the trusted worker channel. Use the public request and response models
at transport boundaries.

## Alternatives

Using one pickle-based format on both sides would allow untrusted input to trigger code
execution. Sending live host services to workers would also blur ownership.

## Consequences

Process targets and results must be picklable. Worker-local resources need their own
initialization. A different worker trust boundary requires a new protocol decision.

## Evidence

[Registration](../../src/fastinvoke/command_registry.py) · [Worker codec](../../src/fastinvoke/execution/_worker.py) · [Process tests](../../tests/integration/test_workers.py)
