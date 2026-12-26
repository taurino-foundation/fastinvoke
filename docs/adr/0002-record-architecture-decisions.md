# ADR 0002: Record architecture decisions in the repository

## Status

Accepted · Recorded 2026-12-26

## Context

The design notes describe the system as a whole. A contributor changing one contract needs to
find its rationale without reconstructing the entire project history.

## Decision

Use one numbered Markdown record per significant decision in `docs/adr/`. Keep a searchable
index and link each decision to its evidence. Review proposed records with the affected
change.

## Alternatives

A single design document is easy to start but makes replacements hard to trace. An external
tracker separates decisions from the source revisions they explain.

## Consequences

Readers can follow the decision history in Git. Authors must maintain the index and check
links. Revisit this workflow if manual review repeatedly misses contradictions.

## Evidence

[Decision log](README.md) · [Template](template.md) · [Contribution guide](../../CONTRIBUTING.md)
