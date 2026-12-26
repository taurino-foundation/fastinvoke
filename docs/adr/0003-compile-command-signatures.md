# ADR 0003: Compile command signatures at registration

## Status

Adopted in code · Recorded 2026-12-26

Retrospective clarification of [ADR 0001](0001-boundaries.md), not a replacement.

## Context

A handler may combine external arguments with uploads, a window context and trusted services.
A client must not be able to bind a service by supplying a matching argument name.

## Decision

Inspect the callable before publishing its registration. Compile payload validation, aliases,
file policies and injection metadata separately. At dispatch, validate inputs before acquiring
services.

## Alternatives

Inspecting the signature for every call repeats reflection. Treating every annotation as a
payload field would expose host-only parameters and make generated schemas misleading.

## Consequences

Ambiguous aliases and unsupported signatures fail early. Annotations must resolve at
registration, and changing a signature requires compiling it again. Revisit if live handler
replacement becomes a requirement.

## Evidence

[Compiler](../../src/fastinvoke/commands.py) · [Dispatch](../../src/fastinvoke/_dispatch.py) · [Signature tests](../../tests/unit/test_commands.py)
