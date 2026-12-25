"""Dependency lifetimes supported by a FastInvoke container."""

from enum import Enum


class Scope(str, Enum):
    """Define the cache boundary for one registered dependency."""

    SINGLETON = "singleton"
    INVOCATION = "invocation"
    TRANSIENT = "transient"
