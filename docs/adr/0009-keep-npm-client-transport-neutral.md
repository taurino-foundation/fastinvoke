# ADR 0009: Keep the npm client independent of transport selection

## Status

Accepted · Recorded 2026-12-26. Extends [ADR 0008](0008-keep-correlation-in-adapters.md).
The transport choice remains open.

## Context

JavaScript and TypeScript callers need a stable command API before a host connection
has been selected. Concurrent sessions cannot safely share one callback table.

## Decision

Expose a Promise-based `invoke` and an explicit `setTransport` binding. Offer
`createInvoker` for isolated channels. Pass a validated request, reply callback and
lifetime signal to the host. Reject unbound calls immediately. Ship no transport.

## Alternatives

A built-in protocol would prematurely constrain deployment. A global-only binding could
cross session boundaries. Duplicating the adapter in each example invites protocol drift.

## Consequences

The host owns routing, authentication, connection lifetime and cleanup. The browser
example demonstrates one host, not a package default. Revisit if streaming is required.

## Evidence

[Client](../../packages/fastinvoke/src/index.ts) · [Binding tests](../../packages/fastinvoke/test/client.test.mjs) · [Python contract](../../packages/fastinvoke/test/python_contract.py)
