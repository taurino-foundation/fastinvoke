import { createInvoker, DependencyError, isResponse, type Send } from "./invoke.js";

const send: Send = (request, reply) => {
  const response: unknown = JSON.parse(`{"ok":false,"data":{
    "name":"DependencyError","code":"DEPENDENCY_ERROR","message":"Service unavailable."}}`);
  if (!isResponse(response)) return reply(null, response);
  reply(response.ok ? request.result_id : request.error_id, response);
};

try {
  const result = await createInvoker(send)("find_users", { limit: 20 });
  if (!Array.isArray(result)) throw new TypeError("Expected an array.");
  console.log(result.length);
} catch (error: unknown) {
  if (error instanceof DependencyError) console.log(error.code);
  else throw error;
}
