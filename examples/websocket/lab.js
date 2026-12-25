import { decode } from "@msgpack/msgpack";
import { createInvoker, CommandValidationError, DependencyError, ExecutionError } from "../javascript/invoke.ts";

// A response settles a Promise. A second frame confirms server-side cleanup.
export function connect(status) {
  const [port, token] = location.hash.slice(1).split(":");
  if (!/^\d{1,5}$/.test(port) || !token) {
    status(null, "Mit Python starten");
    return;
  }
  const ws = new WebSocket(`ws://127.0.0.1:${port}`);
  ws.binaryType = "arraybuffer";
  const pending = new Map();
  let host, current;
  ws.onopen = () => ws.send(token);
  ws.onclose = () => {
    for (const p of new Set(pending.values())) p.fail();
    status(null, "Getrennt");
  };
  ws.onmessage = ({ data }) => {
    try {
      const binary = typeof data !== "string";
      const frame = binary ? decode(new Uint8Array(data)) : JSON.parse(data);
      if (frame.schema && !host) {
        host = frame;
        status({ host, call, ws }, "Verbunden");
        return;
      }
      const job = pending.get(frame.done ?? frame.id);
      if (!job) return;
      if (frame.done) {
        job.finish(frame.trace);
        return;
      }
      job.binary = binary;
      job.reply(frame.id, frame.reply);
    } catch {
      ws.close(4001);
    }
  };
  const invoke = createInvoker((req, reply) => {
    const job = current;
    const { method, args, result_id: rid, error_id: eid } = req;
    const request = job.spec.legacy ? { cmd: method, payload: args, callback: rid, error: eid } : req;
    Object.assign(job, { request, reply, rid, eid });
    pending.set(rid, job);
    pending.set(eid, job);
    ws.send(JSON.stringify({ request, binary: job.spec.binary, file: job.file }));
  });
  async function call(spec, args, file) {
    if (ws.readyState !== 1) throw Error("Keine Verbindung");
    const start = performance.now(),
      controller = new AbortController();
    const job = (current = { spec, file });
    const done = new Promise((resolve) => {
      job.finish = resolve;
      job.fail = () => {
        controller.abort();
        resolve([]);
      };
    });
    const timer = setTimeout(job.fail, 15000);
    let value, error;
    try {
      const response = invoke(spec.method, args, { timeoutMs: spec.timeout || 14000, signal: controller.signal });
      if (!job.request) await response;
      if (spec.abort) setTimeout(() => controller.abort(), 20);
      try {
        value = await response;
      } catch (e) {
        error = e;
      }
      const ms = performance.now() - start;
      const trace = await done;
      const data = error
        ? {
            name: error.name,
            code: error.code,
            message: error.message,
            details: error.details,
            errors: error.errors?.map((e) => ({ name: e.name, message: e.message })),
          }
        : value;
      return { request: job.request, data, trace, ms, wire: job.binary ? "MessagePack" : "JSON", error };
    } finally {
      clearTimeout(timer);
      pending.delete(job.rid);
      pending.delete(job.eid);
    }
  }
  return ws;
}

export { cases } from "./cases.js";
export async function run(link, spec, args, selected) {
  let file, size;
  if (spec.upload || spec.large) {
    if (selected?.size > 65536) throw Error("Maximal 64 KiB.");
    const bytes = spec.large
      ? new Uint8Array(65537)
      : selected
        ? new Uint8Array(await selected.arrayBuffer())
        : new TextEncoder().encode("Fast");
    size = bytes.length;
    let raw = "";
    for (const b of bytes) raw += String.fromCharCode(b);
    file = btoa(raw);
  }
  const { call, host } = link;
  const order = [];
  const issue = async (a, key) => {
    const row = await call(spec, a, file);
    order.push(key);
    return row;
  };
  const rows = spec.race
    ? await Promise.all([issue(args, "lang"), issue({ ms: 5 }, "kurz")])
    : [await issue(args, "A")];
  if (spec.twice) rows.push(await issue(args, "B"));
  const pass =
    rows.every(({ error, data, trace, wire }, i) => {
      if (!trace.includes("sent") || wire !== (spec.binary ? "MessagePack" : "JSON")) return false;
      if (typeof spec.check === "function")
        return !error && spec.check(data, spec.race && i ? { ms: 5 } : args, host, trace, size);
      if (!(error instanceof Error) || error.code !== spec.check) return false;
      switch (spec.method) {
        case "mapped":
          return error.details.token === "<redacted>";
        case "missing":
          return error instanceof DependencyError;
        case "group":
          return error instanceof AggregateError && error.errors.length === 2;
        case "greet":
          return error instanceof CommandValidationError;
        case "upload":
          return error instanceof RangeError;
        case "deadline":
          return error instanceof ExecutionError;
        default:
          return true;
      }
    }) &&
    (!spec.race || order[0] === "kurz") &&
    (!spec.twice ||
      (rows[0].data.singleton === rows[1].data.singleton &&
        rows[0].data.invocation[0] !== rows[1].data.invocation[0]));
  return { pass, rows, order };
}