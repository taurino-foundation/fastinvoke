/**
 * Treat a decoded loopback response as unknown until isResponse verifies its
 * envelope. Send links the response to the right callback ID. A typed Promise
 * does not guarantee an array result, so check the application payload too.
 * Run both clients: npm --prefix examples/javascript run example
 */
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
