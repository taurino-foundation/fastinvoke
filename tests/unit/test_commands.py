"""Signature analysis, native validation and safe result conversion."""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal, Optional

import pytest
from annotated_doc import Doc
from pydantic import BaseModel, Field

from fastinvoke.background import BackgroundTasks
from fastinvoke.commands import compile_command
from fastinvoke.dependencies import Depends
from fastinvoke.exceptions import CommandException, CommandValidationError, SerializationError
from fastinvoke.validation import to_wire


class Service:
    """A service without a payload representation."""


class Item(BaseModel):
    """A nested model of the installed Pydantic major."""

    when: date


@dataclass
class Record:
    """A structured handler result."""

    item: Item


def example(
    ctx: Service,
    tasks: BackgroundTasks,
    db: Annotated[str, Doc("Private connection."), Depends("primary")],
    user_id: Annotated[int, Field(gt=0), Doc("Public identifier.")],
    optional: Optional[str],
    items: list[Item],
    mode: Literal["fast"] = "fast",
) -> list[Item]:
    """Return validated items."""
    return items


@pytest.mark.asyncio
async def test_description_and_native_validation() -> None:
    command = compile_command(example, Service)
    assert command.context == "ctx" and command.background == "tasks"
    assert command.dependencies == {"db": (str, "primary")}
    info = command.describe()
    assert info["params"] == ["user_id", "optional", "items", "mode"]
    assert info["injected"] == ["ctx", "tasks", "db"]
    assert "primary" not in json.dumps(info)
    assert "Public identifier." in json.dumps(info)
    assert set(info["schema"]["properties"]) == set(info["params"])
    assert set(info["schema"]["required"]) == {"user_id", "optional", "items"}
    payload = {"userId": 2, "optional": None, "items": [{"when": "2025-01-03"}]}
    data = await command.validate(payload, None)
    assert data == {
        "user_id": 2,
        "optional": None,
        "items": [Item(when=date(2025, 1, 3))],
        "mode": "fast",
    }
    assert to_wire(Record(data["items"][0])) == {"item": payload["items"][0]}
    for change in ({"userId": 0}, {"user_id": 2}, {"db": "private"}, {"ctx": {}}, {"extra": 1}):
        with pytest.raises(CommandValidationError):
            await command.validate({**payload, **change}, {})
    del payload["optional"]
    with pytest.raises(CommandValidationError) as caught:
        await command.validate(payload, None)
    assert caught.value.details[0]["loc"] == ["optional"]


@pytest.mark.asyncio
async def test_aliases_and_redaction() -> None:
    def run(display_name: Annotated[int, Field(alias="external")]) -> None:
        pass

    cmd = compile_command(run, None)
    for name in ("display_name", "displayName", "external"):
        assert await cmd.validate({name: 3}, {}) == {"display_name": 3}
    with pytest.raises(CommandValidationError) as exc:
        await cmd.validate({"external": "NOT_FOR_CLIENT"}, {})
    assert "NOT_FOR_CLIENT" not in json.dumps(exc.value.details)


@pytest.mark.asyncio
async def test_empty_and_untyped() -> None:
    def run(value):
        pass

    assert await compile_command(run, None).validate({"value": None}, {}) == {"value": None}
    empty = compile_command(lambda: None, None)
    assert await empty.validate(None, None) == {}
    with pytest.raises(CommandException):
        await empty.validate({"a": 1}, None)


@pytest.mark.parametrize(
    "value", [object(), float("nan"), [float("inf")], 2**64, -(2**63) - 1, b"\xff"]
)
def test_unsupported_outputs(value: Any) -> None:
    with pytest.raises(SerializationError):
        to_wire(value)


@pytest.mark.parametrize("value", [Decimal("NaN"), {"rate": [Decimal("Infinity")]}, {1: 2, "1": 3}])
def test_lossy_results(value: Any) -> None:
    with pytest.raises(SerializationError):
        to_wire(value)


@pytest.mark.asyncio
async def test_forward_reference_and_nested_values() -> None:
    async def lookup(
        record: "Item", pairs: list[tuple[int, str]], note: Optional[str] = None
    ) -> None:
        pass

    cmd = compile_command(lookup)
    assert cmd.describe()["async"]
    data = await cmd.validate({"record": {"when": "2025-01-03"}, "pairs": [[3, "a"]]})
    assert data == {"record": Item(when=date(2025, 1, 3)), "pairs": [(3, "a")], "note": None}
    for value in (object(), float("nan"), 2**64):
        with pytest.raises(CommandValidationError):
            await cmd.validate({"record": value, "pairs": []})


def test_wire_values() -> None:
    assert to_wire({1: (Decimal("1.230"), b"x", 2**64 - 1)}) == {"1": ["1.230", "x", 2**64 - 1]}


@pytest.mark.parametrize(
    "hint",
    [
        Service,
        type[int],
        Annotated[list[int], Depends()],
        Annotated[int, Depends(), Depends()],
        "UnknownClass",
    ],
)
def test_invalid_types(hint: Any) -> None:
    def run(value: Any) -> None:
        pass

    run.__annotations__["value"] = hint
    with pytest.raises(TypeError):
        compile_command(run, None)


def test_signature_conflicts() -> None:
    def clash(user_id: int, userId: int) -> None:
        pass

    def injected(db: Annotated[int, Depends()] = 3) -> None:
        pass

    for fn in (clash, injected, lambda *args: None, lambda **kwargs: None, lambda x, /: None):
        with pytest.raises(TypeError):
            compile_command(fn, None)
