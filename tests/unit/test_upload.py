"""Tests for transport-supplied binary streams."""

from io import BytesIO
from typing import Annotated, Any

import pytest
from annotated_doc import Doc

from fastinvoke.commands import compile_command
from fastinvoke.datastructures import File, UploadFile
from fastinvoke.dependencies import Depends
from fastinvoke.exceptions import CommandErrorCode as Code
from fastinvoke.exceptions import CommandException


def store(blob: Annotated[bytes, Doc("Content."), File(max_bytes=3)], stream: UploadFile) -> None:
    pass


@pytest.mark.asyncio
async def test_file_lifetime_and_binding() -> None:
    command = compile_command(store, None)
    assert command.describe()["files"]["blob"] == {"as_bytes": True, "max_bytes": 3}
    async with UploadFile(BytesIO(b"abc"), size=3, filename="x") as upload:
        await upload.seek(1)
        assert await upload.read(1) == b"b"
        assert await upload.tell() == 2
        assert await command.validate(None, {"blob": upload, "stream": upload}) == {
            "blob": b"abc",
            "stream": upload,
        }
        assert await upload.tell() == 0
    assert upload.closed
    with pytest.raises(CommandException) as exc:
        await command.validate(None, {"blob": upload})
    assert exc.value.code == Code.INVALID_FILE


@pytest.mark.parametrize(
    ("files", "code"),
    [
        ({}, Code.FILE_REQUIRED),
        ({"other": None}, Code.INVALID_FILE),
        ({"blob": object()}, Code.INVALID_FILE),
        ({"blob": UploadFile(BytesIO(b"abcd"), size=4)}, Code.FILE_TOO_LARGE),
        ({"blob": UploadFile(BytesIO(b"abcd"), size=2)}, Code.FILE_TOO_LARGE),
        ({"blob": UploadFile(BytesIO(b"ab"), size=3)}, Code.INVALID_FILE),
    ],
)
@pytest.mark.asyncio
async def test_bad_file(files: Any, code: Code) -> None:
    with pytest.raises(CommandException) as exc:
        await compile_command(store, None).validate({}, files)
    assert exc.value.code == code


def test_declarations() -> None:
    with pytest.raises(ValueError):
        File(0)
    with pytest.raises(ValueError):
        UploadFile(BytesIO(), size=-1)

    def run(arg: Any) -> None:
        pass

    for hint in (
        Annotated[int, File()],
        Annotated[bytes, File(), File()],
        Annotated[UploadFile, Depends()],
    ):
        run.__annotations__["arg"] = hint
        with pytest.raises(TypeError):
            compile_command(run, None)
