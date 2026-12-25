import { createInvoker, DependencyError } from "./dist/invoke.js";

// A loopback host; keep both routes tied to this request, not the response body.
const invoke = createInvoker(({ method, result_id, error_id }, reply) => {
  if (method === "find_users") reply(result_id, JSON.stringify({ ok: true, data: [] }));
  else reply(error_id, { ok: false, data: {
    name: "DependencyError", code: "DEPENDENCY_ERROR", message: "Service unavailable.",
  } });
});

console.log(await invoke("find_users", { limit: 20 }));
await invoke("offline").catch(error => {
  if (!(error instanceof DependencyError)) throw error;
  console.log(error.code);
});
