import { invoke, createInvoker, type Send, type JsonValue } from 'fastinvoke';
interface Commands {
  double: { args: { value: number }; result: number };
  ping: { args: null; result: string };
}
declare const send: Send;
const call = createInvoker<Commands>(send);
const ok: Promise<number> = call('double', { value: 21 });
const pong: Promise<string> = call('ping');
const raw: Promise<JsonValue> = invoke('free');
const typed: Promise<number> = invoke<number>('double', {value:1});
// @ts-expect-error unknown command
call('other');
// @ts-expect-error required payload
call('double');
// @ts-expect-error wrong argument type
call('double', {value:'21'});
// @ts-expect-error no payload expected
call('ping', {value:1});
declare const name: keyof Commands;
// @ts-expect-error a method union cannot bypass required arguments
call(name);
// @ts-expect-error JSON does not carry functions
invoke('bad',{run:()=>0});
