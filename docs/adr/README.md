# FastInvoke architecture decision log

Use this log to understand **why** FastInvoke works this way. For usage and examples,
see the [project guide](../../README.md) and [cookbook](../../examples/README.md).

| ADR | Decision | Current status |
| --- | --- | --- |
| [0001](0001-boundaries.md) | Explicit boundaries | Accepted |
| [0002](0002-record-architecture-decisions.md) | Record architecture decisions in the repository | Accepted |
| [0003](0003-compile-command-signatures.md) | Compile command signatures at registration | Adopted in code |
| [0004](0004-validate-dependency-lifetimes.md) | Validate dependency lifetimes before construction | Adopted in code |
| [0005](0005-drain-deferred-work.md) | Keep invocation resources alive through deferred work | Adopted in code |
| [0006](0006-bound-outstanding-work.md) | Bound outstanding work by execution mode | Adopted in code |
| [0007](0007-separate-worker-serialization.md) | Keep process serialization private to trusted workers | Adopted in code |
| [0008](0008-keep-correlation-in-adapters.md) | Keep response correlation in transport adapters | Adopted in code |
| [0009](0009-keep-npm-client-transport-neutral.md) | Keep the npm client independent of transport selection | Accepted |
| [0010](0010-validate-client-data.md) | Validate application data in the shared JavaScript client | Accepted |
| [0011](0011-test-runtimes-independently.md) | Test host and client runtimes independently | Accepted |

ADR 0001 is the original record. ADRs 0003–0008 describe behavior already present at
`44d3ded5e487e56c9d6773f5fa4a0851a5a0bac3`. **Adopted in code** identifies a retrospective
record, not a claim that a separate review took place. Recorded dates refer to writing,
not necessarily implementation. Alternatives in retrospective records explain the trade-offs.

## When to write an ADR

Record a choice that changes public behavior, a trust boundary, resource ownership,
concurrency guarantees, dependency policy or compatibility. For example, adding a streaming
response contract needs a decision; renaming an internal variable does not. Skip temporary
experiments and routine fixes that restore an existing contract.

## How to propose a decision

1. Search this table for related decisions. Copy the [template](template.md) into this
   directory. Use the next unused four-digit number and a lowercase action phrase with
   hyphens, for example `0012-define-stream-completion.md`. Never reuse a number.
2. Write in English. Explain one choice, the constraints, the strongest alternative and
   the cost of the chosen approach. Include an observable check and links to evidence.
3. Add a **Proposed** row and link the record in the pull request. Any contributor can
   propose a decision. Ask the maintainer responsible for the affected area to review it.
4. Check that the ID is unique, links resolve, and the proposed contract agrees with its
   tests. Record the dated **Accepted** or **Rejected** outcome and rationale in the ADR
   and update this table. A proposal alone does not change the contract.

## Preserve history

Keep accepted reasoning intact. Append dated observations for new evidence. To replace a
choice, write a new proposal linking its predecessor. Only after acceptance, append a dated
**Superseded by** link to the old record and update both rows. Mark a retired decision
**Deprecated** with a dated explanation if there is no replacement. Keep rejected records.

## Method

FastInvoke uses the [ADR community guidance](https://github.com/architecture-decision-record/architecture-decision-record)
and the Michael Nygard structure, extended with alternatives and evidence. Numbering preserves
existing repository links. No generator, package or hosted service is required.
