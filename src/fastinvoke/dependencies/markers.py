"""Mark an annotated parameter as a dependency supplied by the host.

Depends is a frozen dataclass (slotted on Python 3.10+) used as metadata in typing.Annotated. In
Annotated[Store, Depends("reader")], Store supplies the runtime type and reader
distinguishes that registration from other stores. Omitting the name selects the unnamed
key.

The marker stores a declaration, not a provider or a resolved instance. The command and
dependency compilers interpret it when inspecting signatures; constructing the marker
neither looks up a service nor opens a resource.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from typing import Annotated

from annotated_doc import Doc

from .._dataclass import dataclass


@dataclass(frozen=True, slots=True)
class Depends:
    """Mark a handler parameter for explicit dependency resolution."""

    name: Annotated[str | None, Doc("Optional trusted registration name for this dependency.")] = (
        None
    )
