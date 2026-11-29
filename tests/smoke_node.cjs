// Local smoke test for the fixture wasm32 build. CI uses Wasmtime on both widths.
const assert = require('node:assert/strict');
const fs = require('node:fs');
let exp; const calls = [];
const str = s => { const b = Buffer.from(s,'utf8'); const p = Buffer.alloc(4); p.writeUInt32LE(b.length); return Buffer.concat([p,b]); };
const host = { perlin: { call(op, ptr, len, out, cap) {
  const bytes = Buffer.from(new Uint8Array(exp.memory.buffer, ptr, len));
  calls.push([op,bytes]);
  if (op === 3) { assert(cap >= 8); new DataView(exp.memory.buffer).setBigInt64(out,1234n,true); return 8; }
  if (op === 0x100) return -4;
  return 0;
}}};
exp = new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2])),host).exports;
exp._initialize();
const event = (id,data=Buffer.alloc(0)) => {
  const ptr=exp.perlin_alloc(data.length); assert(ptr>0);
  new Uint8Array(exp.memory.buffer,ptr,data.length).set(data);
  assert.equal(exp.perlin_event(id,ptr,data.length),0); exp.perlin_free(ptr);
};
assert.equal(exp.perlin_subscriptions() & ((1<<1)|(1<<2)|(1<<3)|(1<<5)|(1<<9)|(1<<10)), (1<<1)|(1<<2)|(1<<3)|(1<<5)|(1<<9)|(1<<10));
assert.equal(exp.perlin_subscriptions_word(100),0);
if (exp.perlin_subscriptions_lo) assert.equal(exp.perlin_subscriptions_lo(), exp.perlin_subscriptions());
if (exp.perlin_subscriptions_hi) assert.equal(exp.perlin_subscriptions_hi(), exp.perlin_subscriptions_word(1));
event(1); event(1);
assert.deepEqual(calls.map(c=>c[0]),[1,0x703,0x602]);
assert.equal(calls[0][1].subarray(8).toString(),'Hello from C#!');
let tick=Buffer.alloc(12); tick.writeFloatLE(0.05); tick.writeBigUInt64LE(1n,4);
for(let i=0;i<19;i++)event(3,tick);
event(3,Buffer.alloc(2)); assert.equal(calls.length,3);
event(3,tick); assert.deepEqual(calls.slice(-2).map(c=>c[0]),[3,1]);
const command=Buffer.concat([str('csharphello'),str(''),Buffer.alloc(8)]);
event(10,command);
assert.equal(calls.at(-2)[0],0x702); assert.equal(calls.at(-2)[1].subarray(4).toString(),'Hello from C# — powered by Perlin!');
event(9,Buffer.concat([str('hello'),Buffer.from([1])])); assert.equal(calls.at(-2)[0],0x702);
event(5,Buffer.concat([Buffer.alloc(4),str('José'),str('hello c#'),str('')])); assert.equal(calls.at(-1)[1].subarray(8).toString(),'José');
const p=exp.perlin_alloc(1024*1024); assert(p>0); assert.equal(exp.perlin_alloc(1),0); exp.perlin_free(p); assert.equal(exp.perlin_alloc(1024*1024+1),0);
event(2); const length=calls.length; event(2); event(10,command); assert.equal(calls.length,length);
console.log('wasm32 fixture smoke passed');
