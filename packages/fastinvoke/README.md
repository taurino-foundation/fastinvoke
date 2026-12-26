# fastinvoke · JavaScript and TypeScript

ES modules, bundled declarations and no runtime dependencies. The client handles command
calls, not connections. Importing it performs no I/O. There is no built-in transport.

## Install a local build

In `packages/fastinvoke`, run `npm ci`, `npm test` and `npm pack`. From your application,
run `npm install /path/to/fastinvoke-0.1.0-alpha.0.tgz`. Use a modern ESM environment with
AbortController, timers, AggregateError and Error options. Development uses Node 24.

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
Result types are compile-time expectations, not runtime schema checks. Validate application
results at the boundary. The client checks the envelope, JSON compatibility and IDs.

`timeoutMs` defaults to 30000. `signal` cancels local waiting; neither timeout nor abort
stops remote work automatically. Only `options` is forwarded as request metadata.
Catch `AdapterError` for local failures, `InvokeError` subclasses for command failures and
`AggregateError` for groups. The host chooses how to handle authentication and retries.

Copyright (c) 2026 taurino-foundation · MIT OR Apache-2.0
