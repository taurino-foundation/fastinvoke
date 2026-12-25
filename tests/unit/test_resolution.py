"""Tests for compiled dependency graphs and context-local overrides."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

import pytest
from annotated_doc import Doc

from fastinvoke.dependencies import (
    DependencyContainer,
    DependencyKey,
    Depends,
    Scope,
)
from fastinvoke.dependencies.resolver import DependencyResolver
from fastinvoke.exceptions import (
    DependencyCycleError,
    DependencyNotFoundError,
    InvalidRegistrationError,
    LifecycleError,
    ScopeViolationError,
)


@dataclass(frozen=True)
class Database:
    """Represent a database connection selected for one service graph."""

    name: str


@dataclass(frozen=True)
class Repository:
    """Hold the database selected for repository operations."""

    database: Database


@dataclass(frozen=True)
class Service:
    """Hold a repository used by one application service."""

    repository: Repository


def create_repository(database: Annotated[Database, Depends()]) -> Repository:
    """Build a repository from its explicitly declared database dependency."""
    return Repository(database)


def create_service(repository: Annotated[Repository, Depends()]) -> Service:
    """Build a service from its explicitly declared repository dependency."""
    return Service(repository)


@pytest.mark.asyncio
async def test_compiled_graph_resolves_recursive_annotated_dependencies() -> None:
    """Resolve a nested factory graph without exposing injections as payloads."""
    container = DependencyContainer()
    container.register_singleton(Database, Database("primary"))
    container.register_factory(Repository, create_repository)
    container.register_factory(Service, create_service)
    graph = DependencyResolver(container).compile(Service)
    async with container.invocation():
        result = await graph.resolve()
    assert result.repository.database.name == "primary"


def test_graph_validation_and_traversal_are_static_and_deterministic() -> None:
    """Inspect the compiled graph without invoking any registered factory."""
    calls = 0

    def make_database() -> Database:
        nonlocal calls
        calls += 1
        return Database("unused")

    container = DependencyContainer()
    container.register_factory(Database, make_database)
    container.register_factory(Repository, create_repository)
    graph = DependencyResolver(container).compile(Repository)
    assert graph.validate() is None
    assert graph.traverse() == (
        DependencyKey(Repository, None),
        DependencyKey(Database, None),
    )
    assert calls == 0


def test_compiled_graph_is_invalidated_when_registration_changes() -> None:
    """Require recompilation so a graph cannot use a stale provider snapshot."""
    container = DependencyContainer()
    container.register_singleton(Database, Database("old"))
    graph = DependencyResolver(container).compile(Database)
    container.register_singleton(Database, Database("new"))
    with pytest.raises(LifecycleError, match="recompile"):
        graph.validate()


@pytest.mark.asyncio
async def test_named_dependency_uses_the_exact_trusted_key() -> None:
    """Select a named service through Depends metadata rather than request data."""

    def create_replica_repository(
        database: Annotated[Database, Doc("Read-only store."), Depends("replica")],
    ) -> Repository:
        """Build a repository using only the explicitly named replica."""
        return Repository(database)

    container = DependencyContainer()
    container.register_singleton(Database, Database("primary"), name="primary")
    container.register_singleton(Database, Database("replica"), name="replica")
    container.register_factory(Repository, create_replica_repository)
    graph = DependencyResolver(container).compile(Repository)
    async with container.invocation():
        result = await graph.resolve()
    assert result.database.name == "replica"


def test_compile_rejects_missing_dependencies_before_execution() -> None:
    """Fail registration-time graph compilation for a missing explicit key."""
    container = DependencyContainer()
    container.register_factory(Repository, create_repository)
    with pytest.raises(DependencyNotFoundError):
        DependencyResolver(container).compile(Repository)


def test_compile_rejects_cycles_before_any_provider_runs() -> None:
    """Detect a recursive graph using the visiting path, before any lock is awaited."""
    calls = 0

    def create_a(value: Annotated[Repository, Depends()]) -> Service:
        nonlocal calls
        calls += 1
        return Service(value)

    def create_b(value: Annotated[Service, Depends()]) -> Repository:
        nonlocal calls
        calls += 1
        return Repository(Database(value.repository.database.name))

    container = DependencyContainer()
    container.register_factory(Service, create_a)
    container.register_factory(Repository, create_b)
    with pytest.raises(DependencyCycleError, match=r"Service.*Repository.*Service"):
        DependencyResolver(container).compile(Service)
    assert calls == 0


def test_compile_rejects_captive_shorter_lifetime() -> None:
    """Reject a singleton factory retaining a shorter-lived dependency."""
    container = DependencyContainer()
    container.register(Database, lambda: Database("per invocation"), scope=Scope.INVOCATION)
    container.register_factory(Repository, create_repository)
    with pytest.raises(ScopeViolationError):
        DependencyResolver(container).compile(Repository)


def test_required_factory_arguments_need_an_explicit_depends_marker() -> None:
    """Do not infer arbitrary constructor or callable parameters as dependencies."""

    def unmarked_factory(database: Database) -> Repository:
        """Factory signature with a required but undeclared dependency."""
        return Repository(database)

    container = DependencyContainer()
    container.register_factory(Repository, unmarked_factory)
    with pytest.raises(InvalidRegistrationError, match="Depends"):
        DependencyResolver(container).compile(Repository)


@pytest.mark.asyncio
async def test_nested_overrides_restore_values_and_reset_in_context() -> None:
    """Use the innermost override and restore the prior provider on context exit."""
    container = DependencyContainer()
    container.register_singleton(str, "original")
    with container.override(str, "outer"):
        assert await container.resolve(str) == "outer"
        with container.override(str, "inner"):
            assert await container.resolve(str) == "inner"
        assert await container.resolve(str) == "outer"
    assert await container.resolve(str) == "original"
