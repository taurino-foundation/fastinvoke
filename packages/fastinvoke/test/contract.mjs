// Test harness only. No process or stream dependency is shipped to consumers.
import { createInterface } from 'node:readline';
import assert from 'node:assert/strict';
import { createInvoker, CommandValidationError } from 'fastinvoke';
const lines = createInterface({input:process.stdin});
const incoming = lines[Symbol.asyncIterator]();
const call = createInvoker(async (request, reply) => {
  console.log(JSON.stringify(request));
  const response = JSON.parse((await incoming.next()).value);
  reply(response.ok ? request.result_id : request.error_id, response);
});
try {
  assert.equal(await call('double', {value:21}, {response:Number}), 42);
  await assert.rejects(call('double', {value:'bad'}), CommandValidationError);
} finally { lines.close(); }
