"""Adapt the installed Pydantic major version to a common internal API.

CompatBaseModel forbids extra fields and validates assignments. On Pydantic 1 it
implements the model_validate and model_dump entry points with parse_obj, dict and JSON
conversion. On Pydantic 2 it delegates to the native methods. The before_validator
adapter selects the corresponding pre-validation decorator.

The command compiler uses these helpers to build payload models, extract flat input
aliases and generate schemas using Python field names. Result conversion uses the
installed encoder. This keeps version checks local without promising identical coercion
rules or schema dialects.

Copyright (c) 2026 taurino-foundation
SPDX-License-Identifier: MIT OR Apache-2.0
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pydantic
from pydantic import BaseModel
from typing_extensions import Self

PYDANTIC_V2 = int(pydantic.VERSION.split(".", maxsplit=1)[0]) >= 2

if PYDANTIC_V2:
    from pydantic import ConfigDict

    _MODEL_CONFIG: Any = ConfigDict(extra="forbid", validate_assignment=True)
else:
    _MODEL_CONFIG = None


class CompatBaseModel(BaseModel):
    """Expose v2-style model methods while using the installed native major."""

    if PYDANTIC_V2:
        model_config = _MODEL_CONFIG
    else:

        class Config:
            """Keep input boundaries closed while retaining Pydantic v1 behavior."""

            extra = "forbid"
            validate_assignment = True

    @classmethod
    def model_validate(cls, obj: Any, **kwargs: Any) -> Self:
        """Validate input through the installed major's native validation API."""
        if PYDANTIC_V2:
            return super().model_validate(obj, **kwargs)
        del kwargs
        return cls.parse_obj(obj)

    def model_dump(
        self,
        *,
        mode: str = "python",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Export data through the installed major's native serialization API."""
        if PYDANTIC_V2:
            return super().model_dump(mode=mode, **kwargs)
        if mode == "json":
            import json

            return json.loads(self.json(**kwargs))
        return self.dict(**kwargs)


def before_validator(function: Callable[..., Any]) -> Any:
    """Decorate an input normalizer with the installed major's native API."""
    if PYDANTIC_V2:
        from pydantic import model_validator

        return model_validator(mode="before")(function)
    from pydantic import root_validator

    return root_validator(pre=True, allow_reuse=True)(function)


def _payload_model(fields: dict[str, Any]) -> type[CompatBaseModel]:
    """Use native dynamic fields, preserving nested application models."""
    return pydantic.create_model("CommandArguments", __base__=CompatBaseModel, **fields)


def _payload_schema(model: type[CompatBaseModel]) -> dict[str, Any]:
    """Describe Python parameter names rather than any one accepted alias."""
    if PYDANTIC_V2:
        return model.model_json_schema(by_alias=False)
    return model.schema(by_alias=False)


def _input_names(model: type[CompatBaseModel], name: str) -> list[str]:
    """Return the native input spelling(s) for a dynamic model field."""
    if PYDANTIC_V2:
        alias = model.model_fields[name].validation_alias
        names = getattr(alias, "choices", [alias]) if alias is not None else [name]
    else:
        names = [getattr(model.__fields__[name], "alias", name)]
    if not all(isinstance(item, str) for item in names):
        raise TypeError("Command aliases must be flat string keys")
    return names


def _encode(value: Any) -> Any:
    """Convert model types without silently replacing non-finite floats with null."""
    if PYDANTIC_V2:
        from pydantic_core import to_jsonable_python

        return to_jsonable_python(value, inf_nan_mode="constants")

    import json
    from decimal import Decimal

    from pydantic.json import pydantic_encoder

    def encode(item: Any) -> Any:
        """Keep decimal precision and respect model-specific encoders."""
        if isinstance(item, Decimal):
            return str(item)
        if isinstance(item, BaseModel):
            return json.loads(item.json(allow_nan=False))
        return pydantic_encoder(item)

    return json.loads(json.dumps(value, default=encode, allow_nan=False))
