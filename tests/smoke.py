#!/usr/bin/env python3
"""Run the example guest in Wasmtime against a mock host, never the game."""
import argparse
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from wasm import contract, verify
import wasmtime


def s(text):
    b=text.encode('utf-8'); return struct.pack('<I',len(b))+b

def smoke(path,reference,bits):
    verify(path,reference,bits); mapping=contract(reference,bits)
    config=wasmtime.Config(); config.wasm_memory64=True
    if hasattr(type(config),'wasm_exceptions'): config.wasm_exceptions=True
    engine=wasmtime.Engine(config); store=wasmtime.Store(engine)
    module=wasmtime.Module.from_file(engine,str(path)); linker=wasmtime.Linker(engine)
    calls=[]
    def host(caller,op,ptr,length,out,cap):
        memory=caller.get('memory')
        data=bytes(memory.read(caller,ptr,ptr+length))
        calls.append((op,data))
        if op==3:
            assert cap>=8; memory.write(caller,struct.pack('<q',1234),out); return 8
        if op==0x100: return -4
        return 0
    ptr=wasmtime.ValType.i64() if bits==64 else wasmtime.ValType.i32()
    i32=wasmtime.ValType.i32()
    linker.define_func('perlin','call',wasmtime.FuncType([i32,ptr,i32,ptr,i32],[i32]),host,access_caller=True)
    exp=linker.instantiate(store,module).exports(store)
    exp['_initialize'](store)
    dispatch=next(n for n,v in mapping.items() if v in ('dispatch','dispatch_void'))
    def event(id,data=b''):
        p=exp['perlin_alloc'](store,len(data)); assert p>0
        if data: exp['memory'].write(store,data,p)
        result=exp[dispatch](store,id,p,len(data)); assert result in (None,0)
        exp['perlin_free'](store,p)
    if 'perlin_subscriptions_word' in mapping:
        assert exp['perlin_subscriptions_word'](store,100)==0
    mask=sum(1<<i for i in (1,2,3,5,9,10))
    subs=(exp['perlin_subscriptions'](store) if 'perlin_subscriptions' in mapping else exp['perlin_subscriptions_lo'](store) if 'perlin_subscriptions_lo' in mapping else exp['perlin_subscriptions_word'](store,0))
    assert subs & mask == mask
    if 'perlin_subscriptions_lo' in mapping:
        assert exp['perlin_subscriptions_lo'](store) == subs
    if 'perlin_subscriptions_hi' in mapping:
        assert exp['perlin_subscriptions_hi'](store) == (exp['perlin_subscriptions_word'](store, 1) if 'perlin_subscriptions_word' in mapping else 0)
    for n,v in mapping.items():
        if v in ('enable','enable_status'): exp[n](store)
    event(1);event(1)
    assert [op for op,_ in calls]==[1,0x703,0x602],calls
    assert calls[0][1]==struct.pack('<i',1)+s('Hello from C#!')
    tick=struct.pack('<fQ',0.05,1)
    for _ in range(19): event(3,tick)
    event(3,b'\0\0'); assert len(calls)==3
    event(3,tick); assert [op for op,_ in calls[-2:]]==[3,1]
    command=s('csharphello')+s('')+struct.pack('<Q',0)
    event(10,command); assert calls[-2]==(0x702,s('Hello from C# — powered by Perlin!'))
    event(9,s('hello')+b'\x01'); assert calls[-2][0]==0x702
    event(5,struct.pack('<i',0)+s('José')+s('hello c#')+s('')); assert calls[-1][1]==struct.pack('<i',1)+s('José')
    p=exp['perlin_alloc'](store,1024*1024); assert p>0
    assert exp['perlin_alloc'](store,1)==0; exp['perlin_free'](store,p)
    assert exp['perlin_alloc'](store,1024*1024+1)==0
    event(2); count=len(calls); event(2); event(10,command); assert len(calls)==count
    print(f'wasm{bits} mock host smoke passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('wasm',type=Path);p.add_argument('--reference',type=Path,required=True);p.add_argument('--bits',type=int,choices=[32,64],required=True)
    a=p.parse_args(); smoke(a.wasm,a.reference,a.bits)
