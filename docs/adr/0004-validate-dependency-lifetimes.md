# ADR 0004: Validate dependency lifetimes before construction

## Status

Adopted in code · Recorded 2026-12-26

Retrospective clarification of [ADR 0001](0001-boundaries.md), not a replacement.

## Context

A singleton that retains an invocation-scoped connection could use that connection after its
owner has closed it. Cycles can also leave initialization waiting on itself.

## Decision

Compile explicit `Depends` edges using the runtime type and optional trusted name. Reject
cycles, missing registrations and edges to shorter-lived dependencies. Invalidate affected
plans after registration changes.

## Alternatives

Resolving services ad hoc inside factories hides edges until the factory runs. Caching all
objects globally would erase invocation isolation.

## Consequences

Graph validation can find errors without opening resources. Factories must declare required
dependencies; the resolver still has to check actual return types. Revisit if a new lifetime
is introduced.

## Evidence

[Graph compiler](../../src/fastinvoke/dependencies/graph.py) · [Resolver](../../src/fastinvoke/dependencies/resolver.py) · [Resolution tests](../../tests/unit/test_resolution.py)
