import test from 'node:test';
import assert from 'node:assert/strict';
import { invoke, createInvoker, setTransport, AdapterError } from 'fastinvoke';

test('no implicit channel, no fallback after disconnect', async () => {
  await assert.rejects(invoke('ping'), e => e instanceof AdapterError && e.code === 'TRANSPORT_NOT_CONFIGURED');
  const release = setTransport((request, reply) => reply(request.result_id, {ok:true, data:request.args}));
  try {
    assert.deepEqual(await invoke('echo', {label:'local'}), {label:'local'});
    assert.throws(() => setTransport(() => {}), /already/i);
  } finally { release(); }
  await assert.rejects(invoke('ping'), {code:'TRANSPORT_NOT_CONFIGURED'});
});

test('release does not reroute outstanding calls or recycle IDs', async () => {
  let first;
  const release = setTransport((req, reply) => { first = {req,reply}; });
  const pending = invoke('first');
  release();
  const stop = setTransport((req, reply) => {
    assert.notEqual(req.result_id, first.req.result_id);
    reply(req.result_id, {ok:true,data:2});
  });
  release();
  try {
    assert.equal(await invoke('second'), 2);
    first.reply(first.req.result_id, {ok:true,data:1});
    assert.equal(await pending,1);
  } finally { stop(); }
});

test('isolated invokers accept out-of-order results and reject malformed replies', async () => {
  const pending = [];
  const call = createInvoker((req, reply) => { pending.push({req, reply}); });
  const a = call('a');
  const b = call('b');
  const [first, second] = pending;
  second.reply(second.req.result_id, {ok:true, data:'second'});
  first.reply(first.req.error_id, {ok:true, data:'wrong route'});
  await assert.rejects(a, {code:'PROTOCOL_ERROR'});
  assert.equal(await b, 'second');
});
