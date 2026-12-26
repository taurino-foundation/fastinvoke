# fastinvoke · JavaScript and TypeScript

ES modules, bundled declarations and no runtime dependencies. The client handles command
calls, not connections. Importing it performs no I/O. There is no built-in transport.

## Install a local build

In `packages/fastinvoke`, run `npm ci`, `npm test` and `npm pack`. From your application,
run `npm install /path/to/fastinvoke-0.1.0-alpha.2.tgz`. Use a modern ESM environment with
AbortController and timers. Build and run the full development suite with Node 24.
The packed ES2020 modules are also smoke-tested on Node 14, 16, 18, 20, 22 and 26.
On legacy Node 14 use `node --experimental-abortcontroller app.mjs` (tested on 14.21.3).
Missing native AggregateError uses an InvokeError carrying the member errors. These
legacy compatibility checks do not imply that old runtimes receive security fixes.

## JavaScript

```js
import { invoke, AdapterError } from 'fastinvoke';

try {
  const price = await invoke('price', { sku: 'pen' }, { timeoutMs: 2000 });
  console.log(price);
} catch (error) {
  if (!(error instanceof AdapterError) || error.code !== 'TRANSPORT_NOT_CONFIGURED') throw error;
  console.log('Connect a host before invoking commands.');
}
```

## Application binding

Provide a `Send` function at startup, not in each component. This deliberately incomplete
example marks the integration point. Do not register this placeholder in production.

```ts
import { setTransport, type Send } from 'fastinvoke';

const send: Send = (request, reply, lifetime) => {
  // hier benuze das transport
  throw new Error('Implement the application bridge here.');
};
const release = setTransport(send);
// Use invoke across the app. At shutdown:
release();
```

A send receives `{ method, args, options, result_id, error_id }`. Register both IDs before
sending. Deliver the actual response with `reply(id, { ok, data })`, using `result_id` for
success and `error_id` for failure. For a dedicated per-request return path, select the ID
from the response branch. For multiplexed channels, preserve the actual routing ID.
Do not guess which request an unknown ID belongs to. Returning from `send` is not a reply.

Remove both routes when `lifetime` aborts, including on success. A rejected send becomes
`TRANSPORT_ERROR`. `release()` unbinds future calls; it neither closes the channel nor
cancels outstanding calls. A second simultaneous registration is rejected.

## Runtime checks for JavaScript and TypeScript

For one call use `await invoke('price', { sku: 'pen' }, { response: Number })`.
`Number`, `String` and `Boolean` check primitives without coercion. `validate` accepts
an additional synchronous predicate, for example `validate: x => typeof x === 'number' && x > 0`.
For multiple calls, declare one contract per command. This example runs as plain ESM:

```js
import { createInvoker, defineCommands, schema as s } from 'fastinvoke';

const User = s.object({
  id: s.number(),
  name: s.string(),
  email: s.optional(s.nullable(s.string())),
  role: s.union([s.literal('admin'), s.literal('reader')])
});
const commands = defineCommands({
  get_user: { args: s.object({ id: s.number() }), response: User },
  ping: { response: s.string() }
});

// Local demonstration only. Replace this function with your own sender.
const call = createInvoker((request, reply) => {
  const data = request.method === 'ping' ? 'pong' :
    { id: request.args.id, name: 'Ada', role: 'reader' };
  reply(request.result_id, { ok: true, data });
}, { commands });
console.log(await call('get_user', { id: 1 }));
console.log(await call('ping'));
```

In TypeScript, `type UserData = import('fastinvoke').Infer<typeof User>` derives the
result. `CommandMap<typeof commands>` exposes the argument/result pairs. Only declared
commands can run. Omitting `args` means no payload (`null`), not an empty object.
Object schemas reject undeclared keys. `s.array(item)`, `s.tuple([a,b])`, `s.record(item)`,
`s.intersection(a,b)`, `s.lazy(() => node)` and `s.custom(guard)` cover collections,
combined checks, recursion and synchronous predicates. Use `Schema<Tree>` to annotate
a recursive schema. Wire limits still apply. Only use trusted schema definitions.

A command's `args` or `response`, or the per-call `response`, can instead be a Standard
Schema v1 validator (including async validators). External transforms are explicit:
argument outputs must still be valid wire objects or null; result outputs are local.
Use JSON-compatible input, not class instances. No external validator is bundled.

`RequestValidationError` rejects invalid contract arguments before sending.
`ResponseValidationError` rejects invalid success data. Inspect `.method`, `.code`
and `.path` (for example `data.users[0].id`). External failures report only the root
path. Protocol failures and remote command errors retain their own categories.
Timeout and abort stop waiting, not the underlying asynchronous validator. Only use
synchronous `validate` and `s.custom` functions; use a Standard Schema for async checks.

## TypeScript

```ts
import { createInvoker, invoke, type Send } from 'fastinvoke';

interface Commands {
  price: { args: { sku: string }; result: number };
  ping: { args: null; result: string };
}

export function prices(send: Send) {
  const call = createInvoker<Commands>(send);
  return call('price', { sku: 'pen' }); // Promise<number>
}

export const ping = () => invoke<string>('ping');
```

Use one invoker per independent ID namespace. Prefer `createInvoker(send)` for SSR,
multiple sessions and tests. The shared `invoke` binding is scoped to one module instance.
Generic result types alone are compile-time expectations, not runtime schema checks. Validate application
results at the boundary. The client checks the envelope, JSON compatibility and IDs.

`timeoutMs` defaults to 30000. `signal` cancels local waiting; neither timeout nor abort
stops remote work automatically. Only `options` is forwarded as request metadata.
Catch `AdapterError` for local failures, `InvokeError` subclasses for command failures and
`AggregateError` for groups. The host chooses how to handle authentication and retries.

Copyright (c) 2026 taurino-foundation · MIT OR Apache-2.0
