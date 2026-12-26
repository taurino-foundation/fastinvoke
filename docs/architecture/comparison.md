# Why FastInvoke separates planning from execution

| Topic | Useful behavior | Limitation | Decision |
|---|---|---|---|
| Command registry | A registry can compile handler signatures once. Lazy factories share results. | Checking `get()` against None loses a valid value. Registry and lifetime policies are mixed. | Use key membership; separate the payload compiler from provider planning and execution. Preserve factory singleton semantics. |
| Dependency providers | Provider composition, explicit override restoration and reverse dependency shutdown. | Traversal order is not teardown order. Inferring async mode from the first value adds state. | One awaitable resolution API. Validate static paths before acquiring locks. Unwind managed acquisitions in reverse order. |
| Signature validation | Annotations drive validation and documentation from the same fields. | The inspected checkout rejects v1; HTTP parameters and OpenAPI security scopes do not belong in commands. | Separate trusted injections from payload fields, normalize aliases before validation, use native installed Pydantic APIs. |
| Background tasks | Sequential deferred callbacks, AnyIO offload and lifespan ownership. | After sending, an exception cannot replace the response. Shared thread capacity is not admission control. | Explicit response drain, fail-fast ordered tasks and registry-owned execution limits. |

These are static observations, not competitor benchmarks. Caching trades memory and invalidation work for lower warm-path reflection. For fast functions, worker submission and validation may dominate the actual computation.