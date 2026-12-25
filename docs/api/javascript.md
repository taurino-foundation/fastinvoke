# JavaScript and TypeScript adapter

The [reference adapter](../../examples/javascript/invoke.ts) is optional. It has no
runtime package dependencies and does not change Python installation. From
`examples/javascript`, use Node 24 for the examples and test runner:

```sh
npm ci --ignore-scripts
npm test
npm run example
```

`npm run build` compiles strict TypeScript to ES2022 modules under `dist/`.
Import `dist/invoke.js` in a browser, WebView or server with native Error options,
timers and AbortController. Keep its two sibling modules alongside it. In a TS
project use the sources (`invoke.js` resolves to `invoke.ts` under NodeNext).
[JavaScript](../../examples/javascript/example.js) and
[TypeScript](../../examples/javascript/example.ts) both use local loopback hosts.

## Connect a transport

`createInvoker(send, observe?)` returns `invoke(method, args?, callOptions?)`.
One invoker owns one callback namespace. Implement `Send(request, reply, lifetime)`
with your bridge. It can return `void` or a promise for the send operation.
A completed send is **not** a command result. For example, with a host function
that returns an already decoded response per call:

```ts
import { createInvoker, isResponse, DependencyError, InvokeError,
  AdapterError, type InvokeRequest } from './invoke.js';

declare function dispatch(req: InvokeRequest, signal: AbortSignal): Promise<unknown>;
const invoke = createInvoker(async (request, reply, lifetime) => {
  const frame = await dispatch(request, lifetime);
  if (!isResponse(frame)) return reply(null, frame);
  reply(frame.ok ? request.result_id : request.error_id, frame);
}, category => console.warn(category)); // No error contents

try {
  const users = await invoke('find_users', { limit: 20 }, { timeoutMs: 5000 });
  if (!Array.isArray(users)) throw new TypeError('Expected an array.');
  console.log(users.length);
} catch (error: unknown) {
  if (error instanceof DependencyError) console.warn('Check the service.');
  else if (error instanceof InvokeError) console.warn(error.code);
  else if (error instanceof AdapterError) console.warn(error.code);
  else throw error;
}
```

- `InvokeRequest` contains `method` (nonempty string), `args` (named `JsonObject`
  or null), distinct unsigned 32-bit `result_id` and `error_id`, and optional
  JSON `options`. `isRequest(unknown)` checks this canonical shape. Replace
  `cmd`, `payload`, `callback`, `error` respectively; legacy input belongs at
  Python's migration boundary. Never send both aliases. Keep injections out of args.
- `CallOptions` accepts wire `options` (default null), local `signal` and
  `timeoutMs` (1–2147483647, default 30000). Invalid input rejects with TypeError
  or RangeError. Do not mutate nested args/options while sending.
- `Reply(id, response)` accepts JSON text or decoded plain data. `isResponse`
  checks decoded `unknown` before narrowing to `InvokeResponse<JsonValue>`:
  `{ok:true,data:T}` or `{ok:false,data:InvokeErrorData}`. `JsonValue` includes
  finite numbers, booleans, strings, null, arrays and string-keyed JSON objects.
  Validate the command-specific result before using it. `Promise<JsonValue>`
  types success only. Catch or await every returned promise, including chains
  created with `.catch()`. A UI error boundary cannot do this for you.
- The response contains no IDs. Bind `reply` to the originating request. For a
  multiplexed bridge, register both IDs before sending and delete **both** on
  `lifetime` abort (use a one-shot listener). Authenticate the source and verify
  channel ownership before routing. Drop uncorrelated frames; never guess an ID.
  A mismatched ID on a known request rejects only that request. IDs start at
  1 and never wrap. Replace the channel after `ID_EXHAUSTED`.
- `lifetime` ends on **every** settlement, including success. The adapter clears
  the timer, removes the caller's abort listener and ignores duplicate/late replies.
  Send exceptions and returned promise rejections become `TRANSPORT_ERROR`.
  For a known call, pass undecodable MessagePack via `reply(null, null)` to
  report `PROTOCOL_ERROR`, as for malformed JSON. Decode binary frames in the
  host with string keys, no custom objects and size limits before allocation.
- Local `AdapterError.code` also distinguishes `ABORTED` and `TIMEOUT` from
  remote command failures. Stopping the wait does not cancel Python work. Use
  a separate host cancellation mechanism and propagate backend cancellation.
  `Observer` receives a local failure category or `COMMAND_ERROR` for a pending
  call, never a payload. Observer failures issue a fixed warning without changing
  the result. No default error logging or automatic handling of ignored calls.

## Error reconstruction

`InvokeErrorData` requires string `name`, `message` and `code`. Optional `details`
is JSON. A missing/null `cause` creates no cause property. Otherwise the adapter
passes JSON or a recursively reconstructed Error to the native constructor.
Objects containing `name`, `message`, `code` or `errors` in a cause are reserved
for structured errors. `errors` is absent/null except for a nonempty group.

The [factory](../../examples/javascript/errors.ts) looks up exact name/code
pairs. Extend `allow` in source only for reviewed, public categories. It never
looks up globals by wire name. Use `instanceof` and `code`, not message text:

- `InvokeError` extends Error and carries `code` and `details` (default null).
  `DependencyError` includes provider failures; `CommandValidationError` covers
  validation and invalid arguments; `LifecycleError` covers resource transitions;
  `ExecutionError` covers workers, timeouts and concurrency. The public wire name
  may differ from the constructor, e.g. `ValidationError`.
- `CommandError/FILE_TOO_LARGE` becomes RangeError. Explicit host extensions
  `TypeError/TYPE_ERROR` and `RangeError/RANGE_ERROR` require matching semantics.
  Native errors also carry `code` and `details`.
- `AggregateError/INTERNAL_ERROR` reconstructs nested `.errors`; without native
  AggregateError the fallback is an InvokeError carrying the same member array.
  Unknown pairs become a generic `UNKNOWN_COMMAND_ERROR` without remote content.
  Malformed errors, including extra stack fields, produce `PROTOCOL_ERROR`.
- `isError(unknown)` uses `Error.isError` when available. Its `instanceof Error`
  fallback can miss foreign realms. Neither stack nor engine-specific hooks are
  required. JSON and MessagePack carry explicit public data, not prototypes;
  structuredClone/postMessage need not preserve custom fields or subclasses.

Only send approved public messages, details and causes. Apply byte limits in
transport before decoding. The example caps JSON text at 4,194,304 UTF-16 units,
decoded trees at that many key/string units, 100,000 values and depth 32. Error
data additionally has 65,536 units, 4,096 values, 1,024 units per name/message/code,
five nested error levels below the root and 64 members per group. These are
adapter limits, not Python configuration. JavaScript cannot distinguish a decoded
integer `1` from `1.0`; enforce wire numeric types in the decoder and Python model.
