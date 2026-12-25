"""Tests for stable package-level public imports."""

from __future__ import annotations


def test_protocol_and_common_errors_are_reexported() -> None:
    """Allow users to import the stable public API from fastinvoke directly."""
    from fastinvoke import (
        CommandErrorCode,
        CommandException,
        DependencyError,
        FastInvokeError,
        InvokeErrorData,
        InvokeRequest,
        InvokeResponse,
    )

    assert issubclass(CommandException, FastInvokeError)
    assert issubclass(DependencyError, FastInvokeError)
    assert CommandErrorCode.DEPENDENCY_ERROR.value == "DEPENDENCY_ERROR"
    assert InvokeRequest is not None
    assert InvokeResponse is not None
    assert InvokeErrorData is not None


def test_dependency_primitives_are_reexported_from_package_root() -> None:
    """Expose the standalone container and provider API from the package root."""
    from fastinvoke import (
        DependencyContainer,
        Depends,
        FactoryProvider,
        ObjectProvider,
        ResourceProvider,
        Scope,
        SelectorProvider,
        SingletonProvider,
    )

    assert DependencyContainer is not None
    assert Depends().name is None
    assert Scope.SINGLETON.value == "singleton"
    assert all(
        provider is not None
        for provider in (
            FactoryProvider,
            ObjectProvider,
            ResourceProvider,
            SelectorProvider,
            SingletonProvider,
        )
    )


def test_graph_compilation_types_are_reexported() -> None:
    """Expose the graph compiler and immutable compiled graph at package root."""
    from fastinvoke import CompiledDependencyGraph, DependencyResolver

    assert CompiledDependencyGraph is not None
    assert DependencyResolver is not None
