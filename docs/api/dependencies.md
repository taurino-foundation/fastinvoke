# Dependency container

The dependency engine does not require a registry. Register exact Python types and optional trusted names. Never take a name from a request payload.

```python
from collections.abc import AsyncIterator
from typing import Annotated
from fastinvoke.dependencies import DependencyContainer, Depends, ResourceProvider, Scope


async def connection() -> AsyncIterator[str]:
    try:
        yield "primary"
    finally:
        print("released")


def encode(db: Annotated[str, Depends("db")]) -> bytes:
    return db.encode()


async def example() -> None:
    async with DependencyContainer() as container:
        container.register(str, ResourceProvider(connection), name="db", scope=Scope.SINGLETON)
        container.register(bytes, encode, scope=Scope.INVOCATION)
        container.validate()  # No factory calls.
        await container.init_resources()  # Optional singleton warmup.
        async with container.invocation():
            assert await container.resolve(bytes) == b"primary"
            assert await container.resolve(str, name="db") == "primary"
```

## Lifetimes and providers

- `register(T, factory)` defaults to `Scope.TRANSIENT`: one call per resolution. `Scope.INVOCATION` caches inside a fresh `async with container.invocation()` and its child tasks. `Scope.SINGLETON` caches once per container, not per process pool or across containers. A longer lifetime cannot depend on a shorter one.
- `register_factory(T, factory)` **still caches a singleton**. `register_singleton(T, value)` validates immediately and does not take ownership of externally created objects. `register_singleton(type(None), None)` is valid.
- `FactoryProvider` accepts sync and async functions. Declare every required dependency with `Annotated[T, Depends()]` or `Depends("name")`, not by calling `resolve` inside a provider. Additional annotation metadata is ignored for injection. Factories receive keywords; optional unmarked parameters retain defaults. Nothing constructs unregistered classes automatically.
- `ObjectProvider` returns a supplied instance. A standalone `SingletonProvider` has its own cache and `reset()`; in a container the registration owns caching instead. `SelectorProvider` selects among trusted, independently callable providers. Custom providers implement `async provide(self) -> T`; use a factory instead when graph injection is needed.
- `with container.override(T, replacement, name=...)` accepts an instance, provider or factory. Overrides inherit the registration scope and are visible to tasks started in that context. Affected parent caches are isolated; unrelated singletons remain shared. Nested exits restore prior bindings. `reset_overrides()` or `reset_overrides(T, name=...)` resets the current context. Join child tasks before leaving their context.

## Ownership and cleanup

Use `ResourceProvider(factory)` for a sync or async context manager or single-yield generator. Put generator cleanup in `finally`. Resolve through a container, never directly. Resources enter lazily. `await container.init_resources()` warms singletons and, in an invocation, its invocation resources. Transients are never precreated. Transient resources belong to the current invocation or otherwise to the container. Replacing or clearing registrations invalidates affected caches but does not close resources behind existing consumers; their original owner releases them at shutdown.

A failed exclusive initialization rolls back new acquisitions in reverse order. During overlapping resolutions, already published valid children remain owned by their normal lifetime because other consumers can be using them. A failed or cancelled initializer never publishes its own value. Cleanup is shielded against AnyIO cancellation. Managers receive a primary failure on exceptional exit; they cannot suppress it. `ResourceInitializationError` and `ResourceShutdownError` retain Python causes. Simultaneous operation and cleanup errors propagate together in an exception group; cancellation remains a control-flow exception.

The registry normally exits the invocation after dispatch. For pending background work, call `scope.detach()` before a successful exit. The context variable resets immediately on exit; pass already-resolved objects to background work. The response or transport must drain or discard that work and `await scope.aclose()` in `finally`, even on cancellation. Detach never transfers ownership after a failed exit. Drain all handles before closing the container. The creator of an externally supplied container remains responsible for it.

`await container.aclose()` or async context exit releases resources in reverse acquisition order. `container.close()` works for sync-only resources; if any async release is pending it raises `LifecycleError` without consuming any cleanup. Close is idempotent. Do not register, replace, clear or close during resolution, overrides or open invocations. Warmup requires exclusive resolution.

## Execution and inspection

Use one host event loop per container and create fresh containers in workers. No loop or global policy is installed. Independent graph branches run in an AnyIO task group; per-key locks protect first initialization. Apply host cancellation scopes and concurrency limits around calls. Sync factories and managers run inline by default. `FactoryProvider(blocking_factory, threaded=True)` uses AnyIO's worker limiter and copied context; cancellation cannot forcibly stop a running worker. Never offload thread-affine values. Managers must allow entry and release in different tasks on the same loop; keep task-bound cancel scopes and task groups in the host lifespan instead.

`describe()` reports keys, provider classes, scopes, edges, override and initialization state, and graph error codes/paths without serializing values. `validate()` checks every graph; `traverse()` returns unique depth-first keys. `DependencyResolver(container).compile(T, name=...)` targets one graph. Recompile after structural changes. Missing dependencies, cycles, invalid signatures and scope errors fail before provider execution. Factory failures raise `ProviderInitializationError` with the original cause; invalid values raise `DependencyTypeError` and may be retried.