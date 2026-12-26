# ADR 0006: Bound outstanding work by execution mode

## Status

Adopted in code · Recorded 2026-12-26

Retrospective clarification of [ADR 0001](0001-boundaries.md), not a replacement.

## Context

A caller can stop waiting before a worker stops running. Releasing capacity immediately would
admit more jobs than the configured bound during repeated timeouts.

## Decision

Use separate admission limits for concrete execution modes. Reject excess work with
`CapacityExceededError`. For submitted executor jobs, retain admission until completion.
Registry dispatch waits for a running thread before releasing its arguments.

## Alternatives

An unbounded queue hides overload. Counting only waiting callers underestimates active work
after cancellation.

## Consequences

Hosts can respond to saturation explicitly. A non-cooperative thread may delay a timeout
response. Running processes can outlive a caller. Revisit when adding an executor with
different cancellation semantics.

## Evidence

[Scheduler](../../src/fastinvoke/execution/_engine.py) · [Concurrency tests](../../tests/concurrency/test_execution.py) · [Thread lifetime tests](../../tests/concurrency/test_dispatch_lifetime.py)
