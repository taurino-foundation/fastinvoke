/** Public ESM interface. Importing it does not open a connection. */
import { makeInvoker, type Invoker, type Send } from "./invoke.js";
export { AdapterError, createInvoker, isRequest, isResponse, isError, InvokeError,
  DependencyError, CommandValidationError, ExecutionError, LifecycleError } from "./invoke.js";
export type { Invoker, CallOptions, Send, Reply, Observer, LocalCode, InvokeRequest,
  InvokeResponse, InvokeErrorData, JsonObject, JsonValue } from "./invoke.js";

let current: Send | undefined;

/** Bind a single application channel. The returned release function is idempotent. */
export function setTransport(send: Send): () => void {
  if (typeof send !== "function") throw new TypeError("Expected a send function.");
  if (current) throw new Error("A transport is already configured.");
  current = send;
  let released = false;
  return () => {
    if (!released) current = undefined;
    released = true;
  };
}

/** Invoke through the current channel. The ID sequence survives rebinding. */
export const invoke: Invoker = makeInvoker(() => current) as Invoker;
export { schema, RequestValidationError, ResponseValidationError } from "./schema.js";
export type { Schema, Infer, Validator, StandardValidator } from "./schema.js";
export { defineCommands } from "./contracts.js";
export type { CommandMap, ContractInvoker, Definitions } from "./contracts.js";
