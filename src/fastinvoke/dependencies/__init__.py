"""Provide a public import surface for dependency injection.

This initializer groups the Depends marker, Scope enum, provider implementations and
container with the graph and invocation types used to inspect and manage them. The names
in __all__ refer to the underlying classes rather than alternate implementations.

Applications can use DependencyContainer without a command registry. Importing this
namespace does not register services, call factories or open resources. Those actions
belong to the container instance and its active scopes.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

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
