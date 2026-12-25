# ADR 1 — Explicit boundaries (accepted)

A command is an ordinary Python function. The registry owns method names and calls the compiler before publishing a registration. DI may run independently. Python chooses injection keys and the execution mode; clients choose neither. Request IDs remain in the adapter so the core cannot complete an unrelated callback.

An injected container or engine is borrowed. The default instances are owned. Responses carrying callbacks keep an invocation lease. Draining is part of the host contract, including when sending failed. Reject shutdown while work is outstanding rather than discarding resources. Avoid global backend selection and implicit process sharing.

Alternatives rejected: treating arbitrary classes as dependencies would make payload schemas ambiguous; dumping exceptions directly would expose credentials; starting a detached task per response would make shutdown nondeterministic.
