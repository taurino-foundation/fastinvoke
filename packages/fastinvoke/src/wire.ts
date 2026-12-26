export type JsonValue = null | boolean | number | string | JsonValue[] | JsonObject;
export type JsonObject = { [key: string]: JsonValue };
export interface InvokeRequest {
  method: string;
  result_id: number;
  error_id: number;
  args: JsonObject | null;
  options?: JsonValue;
}
export interface InvokeErrorData {
  name: string;
  message: string;
  code: string;
  details?: JsonValue;
  cause?: InvokeErrorData | JsonValue;
  errors?: InvokeErrorData[] | null;
}
export type InvokeResponse<T = JsonValue> =
  | { ok: true; data: T }
  | { ok: false; data: InvokeErrorData };

function record(value: unknown): value is Record<string, unknown> {
  if (!value || typeof value !== "object") return false;
  const proto = Object.getPrototypeOf(value);
  return proto === null || proto === Object.prototype;
}

// One shared budget per tree also bounds repeated references and cycles.
function json(value: unknown, diagnostic = false): value is JsonValue {
  let nodes = diagnostic ? 4096 : 100_000;
  let chars = diagnostic ? 65536 : 4_194_304;
  function visit(v: unknown, depth: number): boolean {
    if (--nodes < 0 || depth > 32) return false;
    if (v === null || typeof v === "boolean") return true;
    if (typeof v === "string") return (chars -= v.length) >= 0;
    if (typeof v === "number") return Number.isFinite(v);
    const array = Array.isArray(v);
    if (!array && !record(v)) return false;
    if (array && v.length > nodes) return false;
    const keys = Reflect.ownKeys(v);
    if (array && keys.length !== v.length + 1) return false;
    for (const key of keys) {
      if (array && key === "length") continue;
      if (typeof key !== "string" || (chars -= key.length) < 0) return false;
      if (array && (!/^(0|[1-9]\d*)$/.test(key) || Number(key) >= v.length)) return false;
      const field = Object.getOwnPropertyDescriptor(v, key);
      if (!field?.enumerable || !("value" in field) || !visit(field.value, depth + 1)) return false;
    }
    return true;
  }
  return visit(value, 0);
}

function uint32(id: unknown): id is number {
  return typeof id === "number" && Number.isInteger(id) && id >= 0 && id <= 0xffffffff;
}

export function isRequest(v: unknown): v is InvokeRequest {
  return record(v) && json(v) && Object.keys(v).every(k =>
    ["method", "args", "options", "result_id", "error_id"].includes(k)) &&
    typeof v.method === "string" && v.method.length > 0 && (v.args === null || record(v.args)) &&
    uint32(v.result_id) && uint32(v.error_id) && v.result_id !== v.error_id;
}

export function structured(v: unknown): v is Record<string, unknown> {
  return record(v) && ["name", "message", "code", "errors"].some(k => Object.prototype.hasOwnProperty.call(v, k));
}

export function diagnostic(v: unknown, depth = 0): v is InvokeErrorData {
  if (depth > 5 || !record(v) || !Object.keys(v).every(k =>
    ["name", "message", "code", "details", "cause", "errors"].includes(k))) return false;
  if (![v.name, v.message, v.code].every(x => typeof x === "string" && x.length <= 1024)) return false;
  if (structured(v.cause) && !diagnostic(v.cause, depth + 1)) return false;
  if (v.errors == null) return v.name !== "AggregateError";
  return v.name === "AggregateError" && Array.isArray(v.errors) && v.errors.length > 0 &&
    v.errors.length <= 64 && v.errors.every(e => diagnostic(e, depth + 1));
}

export function isResponse(v: unknown): v is InvokeResponse {
  if (!record(v) || !json(v) || Object.keys(v).length !== 2 || !Object.prototype.hasOwnProperty.call(v, "data")) return false;
  return v.ok === true || (v.ok === false && json(v.data, true) && diagnostic(v.data));
}
