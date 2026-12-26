"""Bridge synchronous callables and iterators into an AnyIO application.

run_in_threadpool binds keyword arguments before offloading blocking work. invoke awaits
coroutine functions and async callable objects directly. For other callables it offloads
the call and awaits the returned value if that value is itself awaitable.

iterate_in_threadpool creates the iterator locally and offloads each next call, using a
sentinel to detect exhaustion. Successive calls need not use the same thread.
run_until_first_complete starts a task group and cancels its siblings when a participant
returns normally; it does not return the winning value.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

import inspect
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from functools import partial
from typing import Annotated, Any, TypeVar

import anyio
from annotated_doc import Doc
from typing_extensions import ParamSpec

P = ParamSpec("P")
T = TypeVar("T")


async def run_in_threadpool(
    func: Annotated[Callable[P, T], Doc("Blocking callable.")], *args: P.args, **kwargs: P.kwargs
) -> Annotated[T, Doc("Result after worker completion.")]:
    """Copy host context into a worker; do not abandon in-flight work."""
    return await anyio.to_thread.run_sync(partial(func, *args, **kwargs))


async def invoke(func: Callable[..., Any], *args: Any) -> Any:
    """Await asynchronous hooks and offload blocking ones."""
    if inspect.iscoroutinefunction(func) or inspect.iscoroutinefunction(type(func).__call__):
        return await func(*args)
    value = await run_in_threadpool(func, *args)
    return await value if inspect.isawaitable(value) else value


async def iterate_in_threadpool(
    iterator: Annotated[Iterable[T], Doc("Thread-safe synchronous source.")],
) -> AsyncIterator[T]:
    """Advance a synchronous iterator without raising StopIteration across tasks."""
    source = iter(iterator)
    end = object()
    while True:
        item: Any = await run_in_threadpool(next, source, end)
        if item is end:
            break
        yield item


async def run_until_first_complete(
    *args: tuple[Callable[..., Awaitable[Any]], dict[str, Any]],
) -> None:
    """Cancel siblings after the first successful return; join before leaving."""
    async with anyio.create_task_group() as group:

        async def race(fn: Callable[..., Awaitable[Any]], kw: dict[str, Any]) -> None:
            """Signal completion inside the group's own cancellation scope."""
            await fn(**kw)
            group.cancel_scope.cancel()

        for fn, kw in args:
            group.start_soon(race, fn, kw)
