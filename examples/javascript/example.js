/**
 * Use createInvoker to turn a callback transport into a Promise. The in-memory
 * sender returns an empty user list and then a dependency failure. Separate IDs
 * let the adapter validate the reply route and reconstruct a catchable error.
 * Run both clients: npm --prefix examples/javascript run example
 */
import { createInvoker, DependencyError, schema } from "./dist/examples/javascript/invoke.js";

// A loopback host; keep both routes tied to this request, not the response body.
const invoke = createInvoker(({ method, result_id, error_id }, reply) => {
  if (method === "find_users") reply(result_id, JSON.stringify({ ok: true, data: [] }));
  else reply(error_id, { ok: false, data: {
    name: "DependencyError", code: "DEPENDENCY_ERROR", message: "Service unavailable.",
  } });
});

console.log(await invoke("find_users", { limit: 20 }, {
  response: schema.array(schema.object({ id: schema.number(), name: schema.string() })),
}));
await invoke("offline").catch(error => {
  if (!(error instanceof DependencyError)) throw error;
  console.log(error.code);
});
