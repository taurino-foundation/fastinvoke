/** Local command contracts are never part of a request envelope. */
import type { Infer, Schema, StandardValidator, Validator } from "./schema.js";
import type { CallOptions, Invoker } from "./invoke.js";
import type { JsonObject } from "./wire.js";

export type Definitions = Record<string, { args?: Schema<object> | StandardValidator; response: Validator }>;
export function defineCommands<const C extends Definitions>(commands: C): C {
  return commands;
}
type Input<S> = S extends StandardValidator ? NonNullable<S["~standard"]["types"]>["input"] : Infer<S>;
export type CommandMap<C extends Definitions> = {
  [K in keyof C]: { args: C[K] extends { args: infer S } ? Input<S> : null; result: Infer<C[K]["response"]> }
};
export type ContractInvoker<C extends Definitions> = Invoker<CommandMap<C>>;
export interface ValidatedInvoke {
  <S extends Validator>(method: string, args: JsonObject | null | undefined,
    settings: CallOptions & { response: S }): Promise<Infer<S>>;
  <T>(method: string, args: JsonObject | null | undefined,
    settings: CallOptions & { validate: (value: unknown) => value is T }): Promise<T>;
}
