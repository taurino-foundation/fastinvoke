"""Public dependency markers, lifetimes, providers, and container."""

from .container import DependencyContainer, DependencyKey
from .markers import Depends
from .providers import (
    FactoryProvider,
    ObjectProvider,
    Provider,
    ResourceProvider,
    SelectorProvider,
    SingletonProvider,
)
from .resolver import CompiledDependencyGraph, DependencyResolver
from .resources import InvocationScope
from .scopes import Scope

__all__ = [
    "CompiledDependencyGraph",
    "DependencyContainer",
    "DependencyKey",
    "DependencyResolver",
    "Depends",
    "FactoryProvider",
    "InvocationScope",
    "ObjectProvider",
    "Provider",
    "ResourceProvider",
    "Scope",
    "SelectorProvider",
    "SingletonProvider",
]
