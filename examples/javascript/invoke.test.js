import test from "node:test";
import assert from "node:assert/strict";
import {
  createInvoker, isRequest, isResponse, isError, InvokeError, DependencyError,
  CommandValidationError, ExecutionError, LifecycleError, AdapterError,
} from "./dist/examples/javascript/invoke.js";

const dep = { name: "DependencyError", code: "DEPENDENCY_ERROR", message: "Unavailable" };
const group = (...errors) => ({ name: "AggregateError", code: "INTERNAL_ERROR", message: "Group", errors });
const fail = data => ({ ok: false, data });
const success = { ok: true, data: [1] };
function rejected(data) {
  const invoke = createInvoker((req, reply) => reply(req.error_id, JSON.stringify(fail(data))));
  return invoke("read").then(() => assert.fail("unexpected success"), error => {
    assert.ok(error instanceof Error);
    return error;
  });
}

test("canonical requests only, exact uint32 pairs and named JSON arguments", async () => {
  const valid = { method: "read", result_id: 0, error_id: 0xffffffff, args: null };
  assert.ok(isRequest(valid));
  for (const result_id of [true, "1", -1, 0.1, 2 ** 32, valid.error_id]) {
    assert.equal(isRequest({ ...valid, result_id }), false);
  }
  for (const extra of [{ cmd: "read" }, { args: [] }, { args: { n: NaN } }, { options: new Date() }]) {
    assert.equal(isRequest({ ...valid, ...extra }), false);
  }
  await assert.rejects(createInvoker(assert.fail)("bad", []), TypeError);
});

test("scoped callbacks isolate concurrent calls and release listeners once", async () => {
  const calls = [];
  const invoke = createInvoker((request, reply, signal) => { calls.push({ request, reply, signal }); });
  const a = invoke("read", { limit: 1 }, { options: true });
  const b = invoke("read");
  const [first, second] = calls;
  assert.deepEqual(first.request, { method: "read", args: { limit: 1 }, options: true, result_id: 1, error_id: 2 });
  first.reply(second.request.result_id, success);
  await assert.rejects(a, { code: "PROTOCOL_ERROR" });
  assert.equal(second.signal.aborted, false);
  second.reply(second.request.result_id, success);
  second.reply(second.request.error_id, fail(dep));
  assert.deepEqual(await b, [1]);
  assert.ok(calls.every(call => call.signal.aborted));
});

test("Promise.catch receives real classes, native causes and no remote stack", async () => {
  const data = { ...dep, details: { id: 2 }, cause: { name: "ValidationError", code: "VALIDATION_ERROR",
    message: "Invalid", cause: { ...dep, cause: false } } };
  const invoke = createInvoker((req, reply) => reply(req.error_id, fail(data)));
  const error = await invoke("read").catch(e => e);
  assert.ok(error instanceof DependencyError && error instanceof InvokeError && isError(error));
  assert.equal(error.toString(), "DependencyError: Unavailable");
  assert.deepEqual(error.details, { id: 2 });
  assert.ok(error.cause instanceof CommandValidationError);
  assert.ok(error.cause.cause instanceof DependencyError);
  assert.equal(error.cause.cause.cause, false);
  assert.equal("cause" in await rejected({ ...dep, cause: null, errors: null }), false);
});

test("allowlisted pairs only; unknown pairs cannot expose arbitrary fields", async () => {
  for (const [name, code, Type] of [["ExecutionError", "EXECUTION_TIMEOUT", ExecutionError],
    ["InvokeError", "LIFECYCLE_ERROR", LifecycleError], ["CommandError", "FILE_TOO_LARGE", RangeError],
    ["TypeError", "TYPE_ERROR", TypeError]]) {
    const e = await rejected({ name, code, message: "Invalid" });
    assert.ok(e instanceof Type);
    assert.equal(e.code, code);
  }
  for (const extra of [{ name: "Function" }, { code: "__proto__" }, { name: "constructor" }]) {
    const e = await rejected({ ...dep, ...extra, message: "secret", details: "secret" });
    assert.equal(e.constructor, InvokeError);
    assert.doesNotMatch(e.toString() + JSON.stringify(e), /secret/);
  }
});

test("nested groups preserve members with or without optional runtime helpers", async () => {
  const data = { ...group(group(dep), dep), cause: dep };
  const e = await rejected(data);
  assert.ok(e instanceof AggregateError && e.errors[0] instanceof AggregateError);
  assert.ok(e.errors[0].errors[0] instanceof DependencyError && e.cause instanceof DependencyError);
  const original = globalThis.AggregateError;
  const descriptor = Object.getOwnPropertyDescriptor(Error, "isError");
  try {
    globalThis.AggregateError = undefined;
    delete Error.isError;
    const fallback = await rejected(data);
    assert.ok(isError(fallback) && fallback instanceof InvokeError);
    assert.ok(fallback.errors[0].errors[0] instanceof DependencyError);
  } finally {
    globalThis.AggregateError = original;
    if (descriptor) Object.defineProperty(Error, "isError", descriptor);
  }
});

test("malformed JSON, invalid branches, cycles and oversized trees reject safely", async () => {
  const cyclic = { ...dep };
  cyclic.cause = cyclic;
  let deep = dep;
  for (let i = 0; i < 10; i++) deep = { ...dep, cause: deep };
  for (const raw of ["{secret", null, { ok: 1, data: null }, { ok: true }, { ok: true, data: Infinity },
    fail(cyclic), fail(deep), fail({ ...dep, stack: "secret" }), fail({ ...dep, message: 2 }),
    fail({ ...dep, cause: { code: 1, name: "Bad", message: false } }), fail(group(1)),
    fail(group(...Array(65).fill(dep))), fail({ ...dep, details: "x".repeat(70000) })]) {
    assert.equal(isResponse(raw), false);
    const invoke = createInvoker((req, reply) => reply(req.error_id, raw));
    await assert.rejects(invoke("read"), e => e instanceof AdapterError &&
      e.code === "PROTOCOL_ERROR" && !String(e).includes("secret"));
  }
});

test("transport throws and asynchronous failures are observed even after success", async () => {
  for (const send of [() => { throw "secret"; }, async () => { throw Error("secret"); }]) {
    await assert.rejects(createInvoker(send)("read"), { code: "TRANSPORT_ERROR" });
  }
  const invoke = createInvoker(async (req, reply) => {
    reply(req.result_id, success);
    throw Error("late");
  });
  assert.deepEqual(await invoke("read"), [1]);
});

test("timeout and abort release both callbacks and reject only once", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const events = [];
  let call;
  const invoke = createInvoker((req, reply, signal) => { call = { req, reply, signal }; }, code => events.push(code));
  const controller = new AbortController();
  const pending = invoke("read", null, { signal: controller.signal });
  controller.abort();
  await assert.rejects(pending, { code: "ABORTED" });
  assert.ok(call.signal.aborted);
  await assert.rejects(createInvoker(assert.fail)("read", null, { signal: controller.signal }), { code: "ABORTED" });
  const slow = invoke("read", null, { timeoutMs: 10 });
  t.mock.timers.tick(10);
  await assert.rejects(slow, { code: "TIMEOUT" });
  assert.ok(call.signal.aborted);
  call.reply(call.req.result_id, success);
  assert.deepEqual(events, ["ABORTED", "TIMEOUT"]);
});
