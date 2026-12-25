"""Concurrency tests for compiled graph caching and override isolation."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Annotated

import pytest

from fastinvoke.dependencies import DependencyContainer, Depends
from fastinvoke.dependencies.resolver import DependencyResolver


@dataclass(frozen=True)
class Token:
    """Represent a singleton value resolved through a compiled graph."""

    value: str


@dataclass(frozen=True)
class Client:
    """Represent a client that captures its injected singleton token."""

    token: Token


def create_client(token: Annotated[Token, Depends()]) -> Client:
    """Build a client from one explicitly declared token dependency."""
    return Client(token)


@pytest.mark.asyncio
async def test_concurrent_graph_calls_share_one_singleton_initialization() -> None:
    """Share singleton initialization across overlapping graph resolutions."""
    calls = 0

    async def create_token() -> Token:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return Token("ready")

    container = DependencyContainer()
    container.register_factory(Token, create_token)
    container.register_factory(Client, create_client)
    graph = DependencyResolver(container).compile(Client)
    async with container.invocation():
        results = await asyncio.gather(*(graph.resolve() for _ in range(12)))
    assert calls == 1
    assert all(result.token is results[0].token for result in results)


@pytest.mark.asyncio
async def test_concurrent_overrides_are_isolated_by_context() -> None:
    """Do not let one task's temporary override enter another task's context."""
    container = DependencyContainer()
    container.register_singleton(str, "base")

    async def resolve_as(value: str) -> str:
        with container.override(str, value):
            await asyncio.sleep(0)
            return await container.resolve(str)

    first, second = await asyncio.gather(resolve_as("first"), resolve_as("second"))
    assert (first, second) == ("first", "second")
    assert await container.resolve(str) == "base"
