# ADR 0010: Validate application data in the shared JavaScript client

## Status

Accepted · Recorded 2026-12-26. Extends [ADR 0009](0009-keep-npm-client-transport-neutral.md).

## Context

A string and a number can both be valid wire values. An erased TypeScript annotation
cannot distinguish them at runtime, and plain JavaScript callers need the same checks.

## Decision

Opt into local schemas per call or via a closed command map. Validate arguments before
sending and successful data only after protocol checks. Accept external Standard Schema
validators at the boundary. Keep declarations, callbacks and diagnostics off the wire.

## Alternatives

Generics alone provide no runtime check. Requiring a third-party library would impose
one validation stack on every application.

## Consequences

Existing calls without validators keep their semantics. Client checks never replace
host validation. An async validator may continue after timeout. Revisit for streaming.

## Evidence

[Examples](../../packages/fastinvoke/README.md) · [Runtime checks](../../packages/fastinvoke/test/client.test.mjs) · [Inference](../../packages/fastinvoke/test/types.ts)
