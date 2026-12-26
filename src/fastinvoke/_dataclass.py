"""Preserve slotted dataclasses where supported, using regular dataclasses on 3.9.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING or sys.version_info >= (3, 10):
    from dataclasses import dataclass as dataclass
else:
    import dataclasses

    def dataclass(*, slots: bool = False, **kwargs: Any) -> Any:
        return dataclasses.dataclass(**kwargs)
