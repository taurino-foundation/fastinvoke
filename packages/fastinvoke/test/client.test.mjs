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
import * as sdk from 'fastinvoke';
const echo = data => createInvoker((q, reply) => reply(q.result_id, {ok:true, data}));

test('no coercion and no validation metadata on the wire', async () => {
  await assert.rejects(echo('42')('price', null, {response:Number}), {name:'ResponseValidationError',path:'data'});
  const off = setTransport((q, reply) => {
    assert.deepEqual(Object.keys(q).sort(), ['args','error_id','method','options','result_id']);
    reply(q.result_id, {ok:true,data:42});
  });
  try { assert.equal(await invoke('price', null, {response:Number}),42); } finally {off();}
  await assert.rejects(echo(-1)('price', null, {validate: n => n > 0}), sdk.ResponseValidationError);
});

test('command map checks input before sending and cannot be bypassed', async () => {
  const s = sdk.schema;
  const commands = sdk.defineCommands({
    user:{args:s.object({id:s.number()}), response:s.object({roles:s.array(s.string())})},
    ping:{response:s.string()}
  });
  let sent = 0;
  const call = createInvoker((q, reply) => {
    sent++;
    reply(q.result_id,{ok:true,data:q.method==='ping'?'pong':{roles:['admin',false]}});
  }, {commands});
  for (const args of [null, {id:'1'}, {id:1,extra:true}])
    await assert.rejects(call('user',args), sdk.RequestValidationError);
  await assert.rejects(call('toString'), sdk.RequestValidationError);
  await assert.rejects(call('ping',{}), sdk.RequestValidationError);
  assert.equal(sent,0);
  await assert.rejects(call('user',{id:1},{response:Boolean}),{path:'data.roles[1]'});
  assert.equal(await call('ping'),'pong');
  assert.equal(sent,2);
});

test('optional, nullable, literals, tuples, records, recursion, intersections and custom checks', async () => {
  const s = sdk.schema;
  const item = s.object({label:s.optional(s.nullable(s.string())), children:s.array(s.lazy(()=>item))});
  const shape = s.object({tree:item, pair:s.tuple([s.number(),s.boolean()]),
    tags:s.record(s.union([s.literal('a'),s.literal('b')])),
    count:s.intersection(s.number(),s.custom(n=>n>0))});
  const value = {tree:{children:[{children:[],label:null}]},pair:[1,true],tags:{key:'a'},count:1};
  assert.equal(await echo(value)('test',null,{response:shape}),value);
  for (const invalid of [{count:0},{tags:{key:'c'}},{pair:[1]},{tree:{children:[5]}}])
    await assert.rejects(echo({...value,...invalid})('test',null,{response:shape}), sdk.ResponseValidationError);
});

test('external validators accept async results; first reply owns validation', async () => {
  const standard = validate => ({'~standard':{version:1,vendor:'test',validate}});
  const call = createInvoker((q,reply)=>{
    reply(q.result_id,{ok:true,data:'42'});
    reply(q.result_id,{ok:true,data:'77'});
  });
  assert.equal(await call('test',null,{response:standard(async value=>({value:Number(value)}))}),42);
  for (const validator of [()=>({issues:[{message:'private'}]}),async ()=>{throw Error('private')}])
    await assert.rejects(call('test',null,{response:standard(validator)}), e=>e instanceof sdk.ResponseValidationError && !e.message.includes('private'));
  const wait = standard(()=>new Promise(()=>{}));
  await assert.rejects(call('test',null,{response:wait,timeoutMs:10}),{code:'TIMEOUT'});
  const controller = new AbortController();
  const pending = call('test',null,{response:wait,signal:controller.signal});
  controller.abort();
  await assert.rejects(pending,{code:'ABORTED'});
});

test('strict intersections merge object fields and reject unknown keys', async () => {
  const s = sdk.schema;
  const response = s.intersection(s.object({id:s.number()}), s.object({name:s.string()}));
  const user = {id:1,name:'Kim'};
  assert.deepEqual(await echo(user)('read',null,{response}),user);
  await assert.rejects(echo({...user,bad:true})('read',null,{response}),sdk.ResponseValidationError);
});

test('validated requests do not change between validation and send', async () => {
  const s = sdk.schema;
  const commands = {lookup:{args:s.object({id:s.number()}),response:s.number()}};
  const call = createInvoker((q,reply)=>reply(q.result_id,{ok:true,data:q.args.id}),{commands});
  const args = {id:42};
  const pending = call('lookup',args);
  args.id = 'bad';
  assert.equal(await pending,42);
});

test('command failures bypass validation; aborted validation never sends', async () => {
  const errorCall = createInvoker((q,reply)=>reply(q.error_id,{ok:false,data:{name:'DependencyError',code:'DEPENDENCY_ERROR',message:'failed'}}));
  await assert.rejects(errorCall('a',null,{response:Number}),sdk.DependencyError);
  let sent = false;
  const args = {'~standard':{version:1,validate:async value=>({value})}};
  const call = createInvoker(()=>{sent=true},{commands:{run:{args,response:String}}});
  const control = new AbortController();
  const pending = call('run', {}, {signal:control.signal});
  control.abort();
  await assert.rejects(pending,{code:'ABORTED'});
  await new Promise(resolve=>setTimeout(resolve,0));
  assert.equal(sent,false);
});
