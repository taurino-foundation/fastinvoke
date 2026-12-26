"""Name the cache boundaries available to dependency registrations.

Scope is a string-valued enum. SINGLETON shares a resolved value within its owning
container view, INVOCATION shares it within one invocation and TRANSIENT requests
construction on each resolution. A transient provider can still return the same
underlying object.

The enum carries policy only. The graph compiler checks that dependencies live long
enough for their consumers, while the resolver implements cache selection and the
resource owner handles cleanup.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from enum import Enum


class Scope(str, Enum):
    """Define the cache boundary for one registered dependency."""

    SINGLETON = "singleton"
    INVOCATION = "invocation"
    TRANSIENT = "transient"
