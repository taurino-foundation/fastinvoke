"""Explicit metadata for selecting a dependency in a Python signature."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from annotated_doc import Doc


@dataclass(frozen=True, slots=True)
class Depends:
    """Mark a handler parameter for explicit dependency resolution."""

    name: Annotated[str | None, Doc("Optional trusted registration name for this dependency.")] = (
        None
    )
