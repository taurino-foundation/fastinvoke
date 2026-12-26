import { checked, RequestValidationError, ResponseValidationError, type Validator } from "./schema.js";
import type { ContractInvoker, Definitions, ValidatedInvoke } from "./contracts.js";
import { isRequest, isResponse, type JsonObject, type JsonValue, type InvokeRequest } from "./wire.js";
import { reconstruct } from "./errors.js";
export { isRequest, isResponse, type JsonObject, type JsonValue, type InvokeRequest,
  type InvokeResponse, type InvokeErrorData } from "./wire.js";
export { isError, InvokeError, DependencyError, CommandValidationError, ExecutionError, LifecycleError } from "./errors.js";

// Arguments have already passed bounded JSON validation. Preserve -0 and own __proto__ keys.
function copyArgs(value: JsonValue): JsonValue {
  if (value === null || typeof value !== "object") return value;
  if (Array.isArray(value)) return value.map(copyArgs);
  return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, copyArgs(v)]));
}

const messages = {
  TRANSPORT_NOT_CONFIGURED: "No transport configured. Call setTransport(send) first.",
  PROTOCOL_ERROR: "Invalid command response.",
  TRANSPORT_ERROR: "Command transport failed.",
  TIMEOUT: "Command timed out.",
  ABORTED: "Command aborted.",
  ID_EXHAUSTED: "No more callback IDs available.",
};
export type LocalCode = keyof typeof messages | RequestValidationError["code"] | ResponseValidationError["code"];
export class AdapterError extends Error {
  readonly code: LocalCode;
  constructor(code: keyof typeof messages) {
    super(messages[code]);
    this.name = "AdapterError";
    this.code = code;
  }
}
export type Reply = (id: unknown, response: unknown) => void;
export type Send = (request: Readonly<InvokeRequest>, reply: Reply, lifetime: AbortSignal) => void | Promise<void>;
export type Observer = (code: LocalCode | "COMMAND_ERROR") => void | Promise<void>;
export interface CallOptions {
  validate?: (value: unknown) => boolean;
  options?: JsonValue;
  signal?: AbortSignal;
  timeoutMs?: number;
}

/** One command map per channel. Distribute tuples so method and payload stay correlated. */
export type Invoker<Commands = never> = [Commands] extends [never]
  ? ValidatedInvoke & (<Result = JsonValue>(method: string, args?: JsonObject | null,
      settings?: CallOptions & { response?: never }) => Promise<Result>)
  : <Call extends Calls<Commands>>(...call: Call) => Promise<
      Commands[Call[0]] extends { result: infer R } ? R : never
    >;

type Calls<C> = {
  [K in keyof C & string]: C[K] extends { args: infer A; result: unknown }
    ? [A] extends [null]
      ? [method: K, args?: null, settings?: CallOptions & { response?: never }]
      : [method: K, args: A, settings?: CallOptions & { response?: never }]
    : never
}[keyof C & string];

/** Create a dedicated ID sequence for one logical channel. */
export function createInvoker<const C extends Definitions>(send: Send, config: { commands: C; observe?: Observer }): ContractInvoker<C>;
export function createInvoker<Commands = never>(send: Send, observe?: Observer): Invoker<Commands>;
export function createInvoker(send: Send, config?: Observer | { commands: Definitions; observe?: Observer }): unknown {
  if (typeof send !== "function") throw new TypeError("Expected a send function.");
  if (typeof config === "object" && config !== null) {
    if (!config.commands) throw new TypeError("Expected command definitions.");
    return makeInvoker(() => send, config.observe, config.commands);
  }
  return makeInvoker(() => send, config);
}

/** @internal Resolve once per call, before reading any caller-controlled options. */
export function makeInvoker(channel: () => Send | undefined, observe?: Observer, commands?: Definitions) {
  let next = 1;
  return async function invoke(method: string, args: JsonObject | null = null,
    settings: CallOptions & { response?: Validator } = {}): Promise<unknown> {
    const send = channel();
    if (!send) throw new AdapterError("TRANSPORT_NOT_CONFIGURED");
    const { options = null, signal, timeoutMs = 30_000 } = settings;
    if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 0x7fffffff) {
      throw new RangeError("Invalid timeoutMs.");
    }
    if (next >= 0xffffffff) throw new AdapterError("ID_EXHAUSTED");
    const contract = commands && Object.prototype.hasOwnProperty.call(commands, method) ? commands[method] : undefined;
    if (commands && (!contract?.response || (!contract.args && args !== null))) {
      throw new RequestValidationError(method, "args");
    }
    const rule = contract ? contract.response : settings.response;
    const validate = settings.validate;
    const request = Object.freeze({ method, args, options, result_id: next, error_id: next + 1 });
    if (!isRequest(request)) throw new TypeError("Invalid command request.");
    next += 2;
    return new Promise<unknown>((resolve, reject) => {
      if (typeof AbortController === "undefined") {
        throw new Error("AbortController is required. On Node 14 use --experimental-abortcontroller.");
      }
      const lifetime = new AbortController();
      const abort = () => fail(new AdapterError("ABORTED"));
      const timer = setTimeout(() => fail(new AdapterError("TIMEOUT")), timeoutMs);
      function cleanup() {
        clearTimeout(timer);
        signal?.removeEventListener("abort", abort);
        lifetime.abort();
      }
      function fail(error: Error) {
        if (lifetime.signal.aborted) return;
        cleanup();
        reject(error);
        const code = (error instanceof AdapterError || error instanceof RequestValidationError ||
          error instanceof ResponseValidationError) ? error.code : "COMMAND_ERROR";
        if (observe) void Promise.resolve().then(() => observe(code)).catch(() => {
          console.warn("FastInvoke error observer failed.");
        });
      }
      let received = false;
      function finish(value: unknown) {
        if (lifetime.signal.aborted) return;
        try {
          if (validate !== undefined && validate(value) !== true) throw new TypeError();
        } catch { return fail(new ResponseValidationError(method, "data")); }
        cleanup();
        resolve(value);
      }
      function reply(id: unknown, raw: unknown) {
        if (received || lifetime.signal.aborted) return;
        received = true;
        try {
          if (typeof raw === "string" && raw.length > 4_194_304) throw new RangeError();
          const response: unknown = typeof raw === "string" ? JSON.parse(raw) : raw;
          if (!isResponse(response) || id !== (response.ok ? request.result_id : request.error_id)) {
            fail(new AdapterError("PROTOCOL_ERROR"));
          } else if (response.ok) {
            if (rule === undefined) finish(response.data);
            else void checked(rule, response.data, method, "data").then(finish, fail);
          } else {
            fail(reconstruct(response.data));
          }
        } catch {
          fail(new AdapterError("PROTOCOL_ERROR"));
        }
      }
      if (signal?.aborted) return abort();
      signal?.addEventListener("abort", abort, { once: true });
      function transmit(frame: Readonly<InvokeRequest>) {
        if (lifetime.signal.aborted) return;
        const disconnected = () => { if (!received) fail(new AdapterError("TRANSPORT_ERROR")); };
        try {
          // hier benuze das transport
          void Promise.resolve(send!(frame, reply, lifetime.signal)).catch(disconnected);
        } catch { disconnected(); }
      }
      if (!contract?.args) return transmit(request);
      void checked(contract.args, copyArgs(args), method, "args").then(value => {
        try {
          const frame = Object.freeze({ ...request, args: value });
          if (isRequest(frame)) return transmit(frame);
        } catch { /* Invalid transformed arguments are local failures. */ }
        fail(new RequestValidationError(method, "args"));
      }, fail);
    });
  };
}
