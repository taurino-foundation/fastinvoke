import { diagnostic, type InvokeErrorData, type JsonValue } from "./wire.js";

export class InvokeError extends Error {
  readonly code: string;
  readonly details: JsonValue;
  constructor(data: InvokeErrorData, options?: ErrorOptions) {
    super(data.message, options);
    this.name = data.name;
    this.code = data.code;
    this.details = data.details ?? null;
  }
}
export class DependencyError extends InvokeError {}
export class CommandValidationError extends InvokeError {}
export class LifecycleError extends InvokeError {}
export class ExecutionError extends InvokeError {}

export function isError(value: unknown): value is Error {
  const native = (Error as ErrorConstructor & { isError?: (v: unknown) => boolean }).isError;
  return typeof native === "function" ? native(value) : value instanceof Error;
}

const classes = new Map<string, Map<string, typeof InvokeError>>();
function allow(name: string, type: typeof InvokeError, ...codes: string[]) {
  const entries = classes.get(name) ?? new Map<string, typeof InvokeError>();
  for (const code of codes) entries.set(code, type);
  classes.set(name, entries);
}
allow("DependencyError", DependencyError, "DEPENDENCY_ERROR", "DEPENDENCY_NOT_FOUND",
  "DEPENDENCY_TYPE_ERROR", "DEPENDENCY_CYCLE", "SCOPE_VIOLATION", "PROVIDER_INITIALIZATION_ERROR",
  "DEPENDENCY_OVERRIDE_ERROR");
allow("ValidationError", CommandValidationError, "VALIDATION_ERROR");
allow("InvokeError", LifecycleError, "LIFECYCLE_ERROR");
allow("LifecycleError", LifecycleError, "LIFECYCLE_ERROR");
allow("ResourceError", LifecycleError, "RESOURCE_ERROR", "RESOURCE_INITIALIZATION_ERROR", "RESOURCE_SHUTDOWN_ERROR");
allow("ExecutionError", ExecutionError, "EXECUTION_ERROR", "EXECUTOR_UNAVAILABLE", "EXECUTION_TIMEOUT",
  "WORKER_INITIALIZATION_ERROR", "WORKER_EXECUTION_ERROR", "WORKER_UNAVAILABLE");
allow("ConcurrencyError", ExecutionError, "CONCURRENCY_ERROR", "CAPACITY_EXCEEDED");
allow("CommandError", CommandValidationError, "VALIDATION_ERROR", "INVALID_PARAMS", "FILE_REQUIRED", "INVALID_FILE");
allow("CommandError", ExecutionError, "EXECUTION_ERROR");
allow("CommandError", DependencyError, "DEPENDENCY_ERROR");
allow("CommandError", InvokeError, "NO_HANDLER", "INTERNAL_ERROR");
allow("SerializationError", InvokeError, "SERIALIZATION_ERROR");
allow("InvokeError", InvokeError, "FASTINVOKE_ERROR", "CONFIGURATION_ERROR", "REGISTRATION_ERROR",
  "DUPLICATE_REGISTRATION", "INVALID_REGISTRATION", "ERROR_TRUNCATED");
allow("Error", InvokeError, "INTERNAL_ERROR");

// Internal: only called on the validated failure branch of isResponse.
export function reconstruct(data: InvokeErrorData): Error {
  const { name, code, message, cause, errors } = data;
  const options = cause == null ? undefined : {
    cause: diagnostic(cause) ? reconstruct(cause) : cause,
  };
  // Older runtimes silently ignore ErrorOptions.cause.
  const metadata = { code, details: data.details ?? null };
  function decorate(error: Error): Error {
    if (options && !("cause" in error)) Object.defineProperty(error, "cause", {
      value: options.cause, writable: true, configurable: true,
    });
    return Object.assign(error, metadata);
  }
  if (name === "AggregateError" && code === "INTERNAL_ERROR" && errors) {
    const members = errors.map(reconstruct);
    return typeof AggregateError === "function"
      ? decorate(new AggregateError(members, message, options))
      : Object.assign(decorate(new InvokeError(data, options)), { errors: members });
  }
  if ((name === "CommandError" && code === "FILE_TOO_LARGE") || (name === "RangeError" && code === "RANGE_ERROR")) {
    return decorate(new RangeError(message, options));
  }
  if (name === "TypeError" && code === "TYPE_ERROR") return decorate(new TypeError(message, options));
  const Type = classes.get(name)?.get(code);
  if (Type) return decorate(new Type(data, options));
  return new InvokeError({ name: "InvokeError", code: "UNKNOWN_COMMAND_ERROR", message: "Command failed." });
}
