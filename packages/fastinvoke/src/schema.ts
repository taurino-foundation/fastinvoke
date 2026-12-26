/** Strict, non-coercing checks on JSON trees already bounded by the wire codec. */
const check = Symbol("check");
const keysOf = Symbol("object keys");
type Check = (value: unknown, path: string, allowed?: ReadonlySet<string>) => string | undefined;
export interface Schema<T> {
  readonly [check]: Check;
  readonly [keysOf]?: ReadonlySet<string> | undefined;
  readonly output?: T;
}
interface Optional<T> extends Schema<T | undefined> { readonly optional: true }
type StandardResult = { value: unknown; issues?: undefined } | { issues: readonly unknown[] };
export interface StandardValidator {
  readonly "~standard": {
    readonly version: 1;
    readonly types?: { input: unknown; output: unknown } | undefined;
    validate(value: unknown): StandardResult | Promise<StandardResult>;
  };
}
export type Validator = Schema<unknown> | StandardValidator | StringConstructor | NumberConstructor | BooleanConstructor;
export type Infer<S> = S extends Schema<infer T> ? T : S extends StringConstructor ? string :
  S extends NumberConstructor ? number : S extends BooleanConstructor ? boolean :
  S extends StandardValidator ? NonNullable<S["~standard"]["types"]>["output"] : never;
type Shape = Record<string, Schema<unknown>>;
type ObjectValue<S extends Shape> = {
  -readonly [K in keyof S as S[K] extends Optional<unknown> ? never : K]: Infer<S[K]>
} & {
  -readonly [K in keyof S as S[K] extends Optional<unknown> ? K : never]?: Infer<S[K]>
};

function make<T>(fn: Check, keys?: ReadonlySet<string>): Schema<T> {
  return Object.freeze({ [check]: fn, [keysOf]: keys });
}
function custom<T>(guard: (x: unknown) => x is T): Schema<T>;
function custom(guard: (x: unknown) => boolean): Schema<unknown>;
function custom(guard: (x: unknown) => boolean) {
  return make((x, path) => guard(x) === true ? undefined : path);
}
const text = custom((x): x is string => typeof x === "string");
const numeric = custom((x): x is number => Number.isFinite(x));
const bool = custom((x): x is boolean => typeof x === "boolean");
function object(x: unknown): x is Record<string, unknown> {
  return x !== null && typeof x === "object" && !Array.isArray(x);
}

export const schema = {
  string: (): Schema<string> => text,
  number: (): Schema<number> => numeric,
  boolean: (): Schema<boolean> => bool,
  custom,
  literal<const T extends number | string | boolean | null>(expected: T): Schema<T> {
    return make((x, path) => x === expected ? undefined : path);
  },
  optional<T>(inner: Schema<T>): Optional<T> {
    return { optional: true, [check]: (x, path) => x === undefined ? undefined : inner[check](x, path) };
  },
  nullable<T>(inner: Schema<T>): Schema<T | null> {
    return make((x, path) => x === null ? undefined : inner[check](x, path));
  },
  object<const S extends Shape>(fields: S): Schema<ObjectValue<S>> {
    const entries = Object.entries(fields);
    const keys = new Set(Object.keys(fields));
    return make((x, path, allowed = keys) => {
      if (!object(x)) return path;
      for (const [key, field] of entries) {
        const child = `${path}.${key}`;
        if (!Object.prototype.hasOwnProperty.call(x, key)) {
          if ("optional" in field && field.optional === true) continue;
          return child;
        }
        const error = field[check](x[key], child);
        if (error) return error;
      }
      if (Object.keys(x).some(key => !allowed.has(key))) return path;
    }, keys);
  },
  array<T>(inner: Schema<T>): Schema<T[]> {
    return make((x, path) => {
      if (!Array.isArray(x)) return path;
      for (let i = 0; i < x.length; i++) {
        const error = inner[check](x[i], `${path}[${i}]`);
        if (error) return error;
      }
    });
  },
  tuple<const T extends readonly Schema<unknown>[]>(items: T): Schema<{ -readonly [K in keyof T]: Infer<T[K]> }> {
    return make((x, path) => {
      if (!Array.isArray(x) || x.length !== items.length) return path;
      for (const [i, field] of items.entries()) {
        const error = field[check](x[i], `${path}[${i}]`);
        if (error) return error;
      }
    });
  },
  record<T>(inner: Schema<T>): Schema<Record<string, T>> {
    return make((x, path) => {
      if (!object(x)) return path;
      for (const value of Object.values(x)) {
        const error = inner[check](value, `${path}[*]`);
        if (error) return error;
      }
    });
  },
  union<const T extends readonly Schema<unknown>[]>(choices: T): Schema<Infer<T[number]>> {
    return make((x, path) => choices.some(item => !item[check](x, path)) ? undefined : path);
  },
  intersection<A, B>(a: Schema<A>, b: Schema<B>): Schema<A & B> {
    const left = a[keysOf], right = b[keysOf];
    const keys = left && right ? new Set([...left, ...right]) : undefined;
    return make((x, path, allowed = keys) => a[check](x, path, allowed) ?? b[check](x, path, allowed), keys);
  },
  lazy<T>(get: () => Schema<T>): Schema<T> {
    return make((x, path) => get()[check](x, path));
  },
};

class ValidationError extends Error {
  constructor(readonly method: string, readonly path: string) {
    super(`Invalid ${path === "args" || path.startsWith("args.") ? "arguments" : "response"} for ${method} at ${path}.`);
    this.name = new.target.name;
  }
}
export class RequestValidationError extends ValidationError {
  readonly code = "REQUEST_VALIDATION_ERROR";
}
export class ResponseValidationError extends ValidationError {
  readonly code = "RESPONSE_VALIDATION_ERROR";
}

/** External schemas may transform their output. Never expose raw validator diagnostics. */
export async function checked(rule: Validator, value: unknown, method: string, root: "args" | "data") {
  const Failure = root === "args" ? RequestValidationError : ResponseValidationError;
  let path: string | undefined;
  try {
    if ("~standard" in rule) {
      const spec = rule["~standard"];
      if (spec.version !== 1) throw new TypeError();
      const result = await spec.validate(value);
      if (result.issues === undefined && "value" in result) return result.value;
    } else {
      const native = rule === Number ? numeric : rule === String ? text : rule === Boolean ? bool : rule;
      if (!(check in native)) throw new TypeError();
      path = native[check](value, root);
      if (!path) return value;
    }
  } catch { throw new Failure(method, root); }
  throw new Failure(method, path ?? root);
}
