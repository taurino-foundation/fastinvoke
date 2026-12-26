"""Collect in-process callbacks for execution after a response.

BackgroundTask binds a callable and its arguments with functools.partial. ParamSpec
preserves the callable signature for type checkers. Calling the task delegates to invoke
so synchronous and asynchronous callbacks share one awaitable interface.

BackgroundTasks copies the initial sequence and appends new tasks in order. Awaiting the
collection runs them sequentially; an exception stops later callbacks. The collection
does not schedule itself or clear its list. The response, not the list, controls
one-time delivery of attached work.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from typing import Annotated, Any

from annotated_doc import Doc
from typing_extensions import ParamSpec

from .concurrency import invoke

P = ParamSpec("P")


class BackgroundTask:
    """Bind one callback without scheduling it."""

    def __init__(
        self,
        func: Annotated[Callable[P, Any], Doc("Callback to run after sending.")],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        """Retain arguments until the transport drains the response."""
        self.callback = partial(func, *args, **kwargs)

    async def __call__(self) -> None:
        """Propagate failures to the queue owner."""
        await invoke(self.callback)


class BackgroundTasks:
    """Run callbacks in order, stopping at the first failure."""

    def __init__(
        self,
        tasks: Annotated[
            Sequence[BackgroundTask] | None, Doc("Initial callbacks in execution order.")
        ] = None,
    ) -> None:
        """Isolate the queue from later mutations of the input list."""
        self.tasks = list(tasks or ())

    def add_task(
        self,
        func: Annotated[Callable[P, Any], Doc("Sync or async callback.")],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        """Append work without starting a detached task."""
        self.tasks.append(BackgroundTask(func, *args, **kwargs))

    async def __call__(self) -> None:
        """Execute in FIFO order in the caller's cancellation scope."""
        for task in self.tasks:
            await task()
