# Execution

Choose `ExecutionMode` in trusted Python registration code, not in request data.
`AUTO` awaits coroutine functions (including async callable objects) on the
current loop and offloads synchronous handlers to threads. `ASYNC` and `THREAD`
require a matching declaration. `PROCESS` is explicit. `validate_execution`
checks these declarations without executing the handler. A decorator can run
before its function is bound in the module, so final pickling checks occur when
submitting the job.

```python
from fastinvoke.execution import ExecutionEngine, ExecutionMode


async def invoke(handler, arguments):
    engine = ExecutionEngine(max_workers=4, max_queue=12, timeout=5.0)
    try:
        return await engine.run(handler, arguments, ExecutionMode.AUTO)
    finally:
        await engine.aclose()
```

For repeated requests, share an engine over **one host lifespan and backend**.
The host starts asyncio, uvloop or AnyIO (asyncio/Trio). Install the appropriate
optional extra for Trio or uvloop and choose the loop in the host. An asyncio-only
coroutine cannot run under Trio. No global loop policy or start method is set.
Registry dispatch uses `join_thread=True`: a timeout signals cancellation but does not release the invocation until the thread exits. A non-cooperative thread can therefore delay the response indefinitely. Direct engine calls default to abandoning the wait; callers then own the lifetime of every argument until worker completion.

Thread workers receive a copy of the current context, not independent copies of
the objects it references. Do not pass thread-affine resources or assume stable
thread identity. A synchronous thread handler returning an awaitable is supported: the host awaits it. Process handlers must return serializable results.

## Capacity, cancellation and ownership

- Defaults per concrete mode: four concurrent calls, 64 additional outstanding
  calls and no deadline. Exceeding `max_workers + max_queue` immediately raises
  `CapacityExceededError`. Borrowed pools set their own worker count; the
  engine still limits outstanding jobs. The AnyIO worker limiter also applies
  to off-loop submission, result waits and decoding.
- `timeout` in seconds includes admission to worker execution and queue wait.
  An engine deadline raises `ExecutionTimeoutError`; external cancellation and
  exceptions from local handlers propagate. Async cancellation is cooperative.
  A cancelled await attempts to cancel queued work. Running jobs can still
  mutate state and continue to occupy capacity. Poll `cancellation_requested()`
  between units of thread work. This is not a process interrupt. For processes,
  use an application-owned stop signal installed by the initializer. Don't
  release resources used by abandoned jobs until the jobs are finished.
- Stop accepting work, drain host tasks and hooks, then `await engine.aclose()`
  before releasing resources used by workers. Synchronous `close()` blocks;
  never call it from an owned worker or event loop. Shutdown joins owned jobs,
  including timed-out jobs, so an uncooperative handler can delay shutdown.
  New calls raise `ExecutorUnavailableError`. `thread_executor` and
  `process_executor` are borrowed: their host must drain and shut them down.
- For a queue or custom scheduler, supply `strategies={ExecutionMode.THREAD:
  adapter}`. An `ExecutionStrategy` implements `async run(func, kwargs)` and
  returns the result. Overrides apply **after** AUTO selection. The host owns
  adapter cleanup, remote error translation, context propagation and cancellation.

## Process boundary

Run `python examples/multiprocessing/main.py` from the project root. Use an
importable module function and guard application startup with `if __name__ ==
"__main__"`. The lazy pool uses `spawn` by default. Pass `mp_context` from
`multiprocessing.get_context("forkserver")` on supporting platforms. Do not
fork a running threaded host: pool submission itself runs off-loop. If fork is
unavoidable, supply a prestarted, externally managed executor launched safely
before threads. Do not rely on inherited context or open connections.

`initializer` and `initargs` run once per owned child. Create worker-local
services there; singleton state is not shared. For borrowed pools configure
bootstrap on the pool instead. Resolve worker-local dependencies explicitly or
pass only serializable data. Registry injection, hooks, background tasks and
invocation cleanup stay on the host. Use a context manager inside the handler
for per-call resources. Async handlers require explicit `worker_backend` set to
`"asyncio"` or `"trio"`; each call starts and closes a fresh child-local loop.
Do not cache loop-affine services between such calls. Abrupt process loss cannot
ensure cleanup.

Only trusted Python targets, arguments and results are pickled internally.
Never expose this IPC boundary to clients or use it to decode client bytes.
Do not send registries, tasks, locks, live resources or host contexts. Failures
surface as `SerializationError`, `WorkerInitializationError` (bootstrap raised),
`WorkerUnavailableError` (lost or broken pool) or `WorkerExecutionError` (handler
failed). Recreate the engine after a broken pool. Unexpected exceptions carry
only their type as diagnostics; explicit `CommandException` preserves the public
code and message, not arbitrary details. No automatic retries occur.