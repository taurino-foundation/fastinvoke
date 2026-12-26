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
import {schema as s, defineCommands, type Infer, type Schema} from 'fastinvoke';
const user = s.object({id:s.number(), name:s.optional(s.string()), role:s.union([s.literal('admin'),s.literal('reader')])});
type User = Infer<typeof user>;
const example: User = {id:1,role:'admin'};
// @ts-expect-error literal must match
const wrong: User = {id:1,role:'bad'};
const commands = defineCommands({read:{args:s.object({id:s.number()}), response:user},ping:{response:s.string()}});
const client = createInvoker(send,{commands});
const result: Promise<User> = client('read',{id:42});
const ping: Promise<string> = client('ping');
// @ts-expect-error wrong return type
const bad: Promise<string> = client('read',{id:42});
// @ts-expect-error no string IDs
client('read',{id:'42'});
// @ts-expect-error unknown command
client('write');
// @ts-expect-error cannot override declared response
client('ping',null,{response:Number});
const price: Promise<number> = invoke('price',null,{response:Number});
const rows: Promise<User[]> = invoke('rows',null,{response:s.array(user)});
const coords: Promise<[number,number]> = invoke('coords',null,{response:s.tuple([s.number(),s.number()])});
interface Tree {children:Tree[]}
const tree: Schema<Tree> = s.lazy(()=>s.object({children:s.array(tree)}));
const narrowed: Promise<number> = invoke('count',null,{validate:(x:unknown):x is number=>typeof x==='number'});
