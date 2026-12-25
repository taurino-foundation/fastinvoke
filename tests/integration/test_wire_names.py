"""Pin Python name/code pairs accepted by the strict TypeScript client."""

import pytest

from fastinvoke import CommandErrorCode, CommandException
from fastinvoke.errors import failure


@pytest.mark.anyio
@pytest.mark.parametrize("code", [CommandErrorCode.INVALID_PARAMS, CommandErrorCode.FILE_TOO_LARGE])
async def test_command_error_pair(code):
    """The client uses the stable command code to choose the native error class."""
    result = await failure(CommandException(code, "Rejected"), {})
    assert (result.data["name"], result.data["code"]) == ("CommandError", code.value)
