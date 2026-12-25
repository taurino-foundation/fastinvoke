"""Exercise host ownership, hooks, missing services and dynamic signatures."""

from typing import Annotated, Any

import anyio
import pytest
from pydantic import ValidationError

import fastinvoke as v
from fastinvoke.concurrency import iterate_in_threadpool, run_until_first_complete
from fastinvoke.errors import failure

REQ = v.InvokeRequest(method="call", result_id=2, error_id=3)


def contextual(ctx: str) -> str:
    """Return the host label."""
    return ctx


def combined(x: Annotated[int, v.Depends()], y: Annotated[str, v.Depends()]) -> str:
    """Use two independently resolved inputs."""
    return y * x


def test_registration_guards():
    """Reject invalid declarations atomically and allow synchronous reuse."""
    bad: Any = 42
    with pytest.raises(v.InvalidRegistrationError):
        v.CommandRegistry(context_type=bad)
    registry = v.CommandRegistry()
    registry.bind("host")
    assert registry.context_bound and registry.context_type is str
    with pytest.raises(v.LifecycleError):
        registry.bind("x")
    for key in ("", "taurino.foo"):
        with pytest.raises(v.InvalidRegistrationError):
            registry.register(key, contextual)
    with pytest.raises(v.InvalidRegistrationError):
        registry.register("call", contextual, execution=v.ExecutionMode.PROCESS)
    registry.register("call", contextual)
    with pytest.raises(v.DuplicateRegistrationError):
        registry.register("call", contextual)
    assert registry.list_commands() == ["call"] and registry.is_registered("call")
    registry.registered_keys().clear()
    assert registry.is_registered("call")
    registry.close()
    assert (
        registry.context_type is None
        and not registry.context_bound
        and not registry.registered_keys()
    )
    registry.register("x", contextual)
    registry.close()


@pytest.mark.anyio
async def test_context_and_shutdown():
    """Reject calls after permanent shutdown and isolate observer failures."""
    r = v.CommandRegistry(context_type=str, debug=True, enable_tracing=False)
    with pytest.raises(v.InvalidRegistrationError):
        bad: Any = 1
        r.bind(bad)
    r.register("call", contextual)

    @r.after
    def observer(*args):
        """Simulate a broken observer."""
        raise ValueError

    assert (await r.dispatch(REQ)).data["code"] == "INTERNAL_ERROR"
    r.bind("ok")
    assert (await r.dispatch(REQ)).data == "ok"
    await r.aclose()
    await r.aclose()
    assert (await r.dispatch(REQ)).data["code"] == "LIFECYCLE_ERROR"
    with pytest.raises(v.LifecycleError):
        r.close()


@pytest.mark.anyio
async def test_borrowed():
    """Borrowed services survive registry resets and async shutdown."""
    c = v.DependencyContainer()
    e = v.ExecutionEngine()
    async with v.CommandRegistry(container=c, engine=e) as r:
        r.close()
        r.register("call", combined)
        c.register_singleton(int, 2)
        c.register_singleton(str, "ok")
        assert (await r.dispatch(REQ)).data == "okok"
    assert await c.resolve(str) == "ok"
    assert await e.run(contextual, {"ctx": "ok"}, v.ExecutionMode.AUTO) == "ok"
    await c.aclose()
    await e.aclose()


@pytest.mark.anyio
async def test_error_policy():
    """Trusted mappers may return data but must never leak mapper failures."""
    assert (await failure(v.DependencyError("hidden"), {})).data["code"] == "DEPENDENCY_ERROR"
    assert (await failure(v.ConfigurationError("bad"), {})).data["code"] == "CONFIGURATION_ERROR"

    def broken(_: Exception) -> Any:
        """Simulate a mapper returning an invalid object."""
        return None

    assert (await failure(ValueError(), {Exception: broken})).data["code"] == "INTERNAL_ERROR"
    dto = v.InvokeErrorData(name="Error", message="ok", code="SAFE")
    assert (await failure(ValueError(), {ValueError: lambda _: dto})).data["code"] == "SAFE"
    assert f"{v.CommandErrorCode.NO_HANDLER:>12}" == "  NO_HANDLER"


@pytest.mark.anyio
async def test_concurrency_helpers():
    """Observe iteration completion and join cancelled siblings."""
    assert [i async for i in iterate_in_threadpool([1, 2])] == [1, 2]
    with anyio.fail_after(2):
        await run_until_first_complete((anyio.sleep_forever, {}), (anyio.sleep, {"delay": 0}))


@pytest.mark.anyio
async def test_background_failure(caplog):
    """A task failure is reported without exposing its contents or rerunning the queue."""
    reply = v.InvokeResponse(ok=True, data=1)

    async def broken():
        """Raise a private application failure."""
        raise ValueError("hidden")

    reply.attach_background(broken)
    with pytest.raises(v.LifecycleError):
        reply.attach_background(broken)
    await reply.run_background()
    assert "ValueError" in caplog.text and "hidden" not in caplog.text


def test_boundaries():
    """Keep nested diagnostics bounded and reject cyclic arguments."""
    cyclic: list[Any] = []
    cyclic.append(cyclic)
    for args in (1, {"value": cyclic}):
        with pytest.raises(ValidationError):
            v.InvokeRequest.from_any({**REQ.model_dump(), "args": args})
    assert v.InvokeRequest.from_any({**REQ.model_dump(), "args": {"x": [True, 1.5]}}).args
    d = {None: 2, "a": float("nan"), **{str(i): i for i in range(100)}}
    info = v.InvokeErrorData(name="Error", code="X", message="test", details=d)
    assert isinstance(info.details, dict)
    assert "<truncated>" in info.details and info.details["a"] == "<non-finite number>"
    cause = v.InvokeErrorData(name="Error", code="X", message="x", cause=info).cause
    assert isinstance(cause, dict) and cause["code"] == "X"
    assert v.InvokeErrorData.from_exception(ValueError(), _depth=6).code == "ERROR_TRUNCATED"


def test_ambiguous_commands():
    """Check that ambiguous annotations cannot be published."""

    def two(a: str, b: str):
        pass

    def queue(a: v.BackgroundTasks, b: v.BackgroundTasks):
        pass

    def conflict(value: Annotated[str, v.Depends()]):
        pass

    def private(_arg: int):
        pass

    def nested(value: list[Annotated[int, v.Depends()]]):
        pass

    for fn in (two, queue, conflict, private, nested):
        with pytest.raises(v.InvalidRegistrationError):
            v.compile_command(fn, str)

    def plain(value: list[Annotated[int, "description"]]):
        pass

    assert v.compile_command(plain).describe()["params"] == ["value"]
