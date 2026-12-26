// Runs against the packed SDK without a test runner or build dependencies.
import { strict as assert } from 'assert';
import { createInvoker, schema, invoke, setTransport, DependencyError } from 'fastinvoke';

const expected = process.argv[2];
assert.equal(process.versions.node.split('.')[0], expected);
await assert.rejects(invoke('ping'), { code: 'TRANSPORT_NOT_CONFIGURED' });
const off = setTransport((q, reply) => reply(q.result_id, { ok: true, data: 'pong' }));
assert.equal(await invoke('ping', null, { response: String }), 'pong');
off();
const commands = { read: {
  args: schema.object({ value: schema.array(schema.number()) }),
  response: schema.number(),
} };
let sent = 0;
const call = createInvoker((q, reply, lifetime) => {
  sent++;
  assert.equal(lifetime.aborted, false);
  reply(q.result_id, {ok:true, data:q.args.value[0]});
}, { commands });
const args = {value:[42]};
const result = call('read',args);
args.value[0] = 0;
assert.equal(await result,42);
await assert.rejects(call('read',{value:['42']}),{code:'REQUEST_VALIDATION_ERROR'});
assert.equal(sent,1);
const wrong = createInvoker((q,r) => r(q.result_id,{ok:true,data:'42'}));
await assert.rejects(wrong('price',null,{response:Number}),{code:'RESPONSE_VALIDATION_ERROR'});
const failure = createInvoker((q,r) => r(q.error_id,{ok:false,data:{
  name:'DependencyError',code:'DEPENDENCY_ERROR',message:'offline',cause:'retry'
}}));
await assert.rejects(failure('read'), e => e instanceof DependencyError && e.cause === 'retry');
let released = false;
const pending = createInvoker((q,r,signal) => {
  signal.addEventListener('abort', () => { released = true; });
});
const controller = new AbortController();
const wait = pending('wait',null,{signal:controller.signal});
controller.abort();
await assert.rejects(wait,{code:'ABORTED'});
assert.equal(released,true);
await assert.rejects(pending('wait',null,{timeoutMs:10}),{code:'TIMEOUT'});
console.log(`Node ${process.version}: SDK runtime passed`);
