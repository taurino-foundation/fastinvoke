# ADR 0008: Keep response correlation in transport adapters

## Status

Adopted in code · Recorded 2026-12-26

Retrospective clarification of [ADR 0001](0001-boundaries.md), not a replacement.

## Context

Concurrent browser requests can complete out of order. An in-process caller, however, already
receives the response directly and needs no transport routing fields on it.

## Decision

Validate `result_id` and `error_id` on the request. Serialize only `ok` and `data` in the core
response. The adapter associates a reply with its original call and selects the matching ID
for success or failure.

## Alternatives

Matching by arrival order breaks under concurrency. Adding transport routing fields to every
core response changes the public envelope for all hosts.

## Consequences

Adapters must track outstanding calls and discard stale replies. The response remains
independent of the transport. Revisit for multi-response streaming, where one completion
cannot describe the entire exchange.

## Evidence

[Protocol](../../src/fastinvoke/protocol.py) · [Envelope tests](../../tests/unit/test_protocol.py) · [Adapter tests](../../examples/javascript/invoke.test.js)
