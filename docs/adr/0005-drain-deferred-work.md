# ADR 0005: Keep invocation resources alive through deferred work

## Status

Adopted in code · Recorded 2026-12-26

Retrospective clarification of [ADR 0001](0001-boundaries.md), not a replacement.

## Context

A receipt callback may still need an invocation-owned outbox after the host has sent the
command result. Sending the response can itself fail.

## Decision

When work is queued, attach a drain callback to the response and detach the successful
invocation. The host awaits `reply.run_background()` in a `finally` block around delivery.
Cleanup runs even when a queued callback fails.

## Alternatives

Closing at handler return releases resources too early. Starting untracked tasks leaves
shutdown unable to account for pending work.

## Consequences

The host has an explicit cleanup obligation. Callbacks run in order and an error can prevent
later callbacks from running. This does not guarantee delivery after a crash. Revisit for
durable jobs.

## Evidence

[Dispatch](../../src/fastinvoke/_dispatch.py) · [Host tests](../../tests/integration/test_host.py) · [Receipt example](../../examples/notifications/main.py)
