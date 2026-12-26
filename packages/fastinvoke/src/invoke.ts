import { isRequest, isResponse, type JsonObject, type JsonValue, type InvokeRequest } from "./wire.js";
import { reconstruct } from "./errors.js";
export { isRequest, isResponse, type JsonObject, type JsonValue, type InvokeRequest,
  type InvokeResponse, type InvokeErrorData } from "./wire.js";
export { isError, InvokeError, DependencyError, CommandValidationError, ExecutionError, LifecycleError } from "./errors.js";

const messages = {
  TRANSPORT_NOT_CONFIGURED: "No transport configured. Call setTransport(send) first.",
  PROTOCOL_ERROR: "Invalid command response.",
  TRANSPORT_ERROR: "Command transport failed.",
  TIMEOUT: "Command timed out.",
  ABORTED: "Command aborted.",
  ID_EXHAUSTED: "No more callback IDs available.",
};
export type LocalCode = keyof typeof messages;
export class AdapterError extends Error {
  readonly code: LocalCode;
  constructor(code: LocalCode) {
    super(messages[code]);
    this.name = "AdapterError";
    this.code = code;
  }
}
export type Reply = (id: unknown, response: unknown) => void;
export type Send = (request: Readonly<InvokeRequest>, reply: Reply, lifetime: AbortSignal) => void | Promise<void>;
export type Observer = (code: LocalCode | "COMMAND_ERROR") => void | Promise<void>;
export interface CallOptions {
  options?: JsonValue;
  signal?: AbortSignal;
  timeoutMs?: number;
}

/** One command map per channel. Distribute tuples so method and payload stay correlated. */
export type Invoker<Commands = never> = [Commands] extends [never]
  ? <Result = JsonValue>(method: string, args?: JsonObject | null, settings?: CallOptions) => Promise<Result>
  : <Call extends Calls<Commands>>(...call: Call) => Promise<
      Commands[Call[0]] extends { result: infer R } ? R : never
    >;

type Calls<C> = {
  [K in keyof C & string]: C[K] extends { args: infer A; result: unknown }
    ? [A] extends [null]
      ? [method: K, args?: null, settings?: CallOptions]
      : [method: K, args: A, settings?: CallOptions]
    : never
}[keyof C & string];

/** Create a dedicated ID sequence for one logical channel. */
export function createInvoker<Commands = never>(send: Send, observe?: Observer): Invoker<Commands>;
export function createInvoker(send: Send, observe?: Observer): unknown {
  if (typeof send !== "function") throw new TypeError("Expected a send function.");
  return makeInvoker(() => send, observe);
}

/** @internal Resolve once per call, before reading any caller-controlled options. */
export function makeInvoker(channel: () => Send | undefined, observe?: Observer) {
  let next = 1;
  return async function invoke(method: string, args: JsonObject | null = null,
    settings: CallOptions = {}): Promise<JsonValue> {
    const send = channel();
    if (!send) throw new AdapterError("TRANSPORT_NOT_CONFIGURED");
    const { options = null, signal, timeoutMs = 30_000 } = settings;
    if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 0x7fffffff) {
      throw new RangeError("Invalid timeoutMs.");
    }
    if (next >= 0xffffffff) throw new AdapterError("ID_EXHAUSTED");
    const request = Object.freeze({ method, args, options, result_id: next, error_id: next + 1 });
    if (!isRequest(request)) throw new TypeError("Invalid command request.");
    next += 2;
    return new Promise<JsonValue>((resolve, reject) => {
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
        const code = error instanceof AdapterError ? error.code : "COMMAND_ERROR";
        if (observe) void Promise.resolve().then(() => observe(code)).catch(() => {
          console.warn("FastInvoke error observer failed.");
        });
      }
      function reply(id: unknown, raw: unknown) {
        if (lifetime.signal.aborted) return;
        try {
          if (typeof raw === "string" && raw.length > 4_194_304) throw new RangeError();
          const response: unknown = typeof raw === "string" ? JSON.parse(raw) : raw;
          if (!isResponse(response) || id !== (response.ok ? request.result_id : request.error_id)) {
            fail(new AdapterError("PROTOCOL_ERROR"));
          } else if (response.ok) {
            cleanup();
            resolve(response.data);
          } else {
            fail(reconstruct(response.data));
          }
        } catch {
          fail(new AdapterError("PROTOCOL_ERROR"));
        }
      }
      if (signal?.aborted) return abort();
      signal?.addEventListener("abort", abort, { once: true });
      const disconnected = () => fail(new AdapterError("TRANSPORT_ERROR"));
      try {
        // hier benuze das transport
        void Promise.resolve(send(request, reply, lifetime.signal)).catch(disconnected);
      } catch {
        disconnected();
      }
    });
  };
}
