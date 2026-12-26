"""Expose the scheduling API without exposing the private worker codec.

The package re-exports ExecutionEngine and cancellation_requested from the scheduler,
plus ExecutionMode, ExecutionStrategy and validate_execution from the policy module.
__all__ identifies the public names available through wildcard imports.

Applications choose a mode or supply a strategy in trusted Python code. Importing these
names creates no engine or executor; the host decides when to construct the engine and
when to close its owned pools.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from ._engine import ExecutionEngine, cancellation_requested
from ._policy import ExecutionMode, ExecutionStrategy, validate_execution

__all__ = [
    "ExecutionEngine",
    "ExecutionMode",
    "ExecutionStrategy",
    "cancellation_requested",
    "validate_execution",
]
