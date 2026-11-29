#!/usr/bin/env python3
"""Small core-Wasm ABI inspector. It does not rewrite compiled modules."""
import json
from pathlib import Path

I32, I64 = 0x7f, 0x7e

class WasmError(ValueError): pass

class Reader:
    def __init__(self, data): self.data=memoryview(data); self.i=0
    def take(self,n):
        if n < 0 or self.i+n > len(self.data): raise WasmError('truncated WASM')
        v=self.data[self.i:self.i+n]; self.i+=n; return v
    def byte(self): return self.take(1)[0]
    def uleb(self):
        v=0
        for shift in range(0,70,7):
            b=self.byte(); v|=(b&127)<<shift
            if b<128: return v
        raise WasmError('oversized LEB128')
    def name(self): return bytes(self.take(self.uleb())).decode('utf-8')
    def vec(self, f): return [f() for _ in range(self.uleb())]
    def limits(self):
        flags=self.uleb(); minimum=self.uleb(); maximum=self.uleb() if flags&1 else None
        if flags&~7: raise WasmError(f'unsupported memory/table flags {flags}')
        return {'bits':64 if flags&4 else 32,'minimum':minimum,'maximum':maximum,'shared':bool(flags&2)}
    def table(self): self.byte(); return self.limits()
    def done(self): return self.i==len(self.data)

def inspect(path):
    r=Reader(Path(path).read_bytes()); types=[]; imported=[]; funcs=[]; exports={}; memories=[]; imports=[]; start=False
    if bytes(r.take(8))!=b'\0asm\x01\0\0\0': raise WasmError('expected core WebAssembly v1, not a component')
    while not r.done():
        sid=r.byte(); s=Reader(r.take(r.uleb()))
        if sid==1:
            def typ():
                if s.byte()!=0x60: raise WasmError('unsupported non-function type in ABI probe')
                return (tuple(s.vec(s.byte)),tuple(s.vec(s.byte)))
            types=s.vec(typ)
        elif sid==2:
            for _ in range(s.uleb()):
                mod,name,kind=s.name(),s.name(),s.byte(); signature=None
                if kind==0:
                    idx=s.uleb(); imported.append(idx); signature=types[idx]
                elif kind==1: s.table()
                elif kind==2: memories.append(s.limits())
                elif kind==3: s.take(2)
                elif kind==4: s.uleb(); s.uleb()
                else: raise WasmError(f'unknown import kind {kind}')
                imports.append((mod,name,kind,signature))
        elif sid==3: funcs=s.vec(s.uleb)
        elif sid==5: memories.extend(s.vec(s.limits))
        elif sid==7:
            for _ in range(s.uleb()):
                name,kind,index=s.name(),s.byte(),s.uleb()
                if name in exports: raise WasmError(f'duplicate export {name}')
                exports[name]=(kind,index)
        elif sid==8: start=True
    signatures={name:types[(imported+funcs)[idx]] for name,(kind,idx) in exports.items() if kind==0}
    return {'exports':exports,'functions':signatures,'memories':memories,'imports':imports,'start':start}

def require(cond, message):
    if not cond: raise WasmError(message)

def contract(path,bits):
    info=inspect(path); p=I64 if bits==64 else I32; f=info['functions']
    require(len(info['memories'])==1 and info['memories'][0]['bits']==bits,'reference has the wrong memory width')
    require(info['exports'].get('memory',(None,))[0]==2,'reference does not export memory')
    expected_call=((I32,p,I32,p,I32),(I32,))
    require(('perlin','call',0,expected_call) in info['imports'],'reference has no matching perlin.call import')
    # C SDK signatures, with pointer widths derived from the core module.
    known={'perlin_alloc':((I32,),(p,)), 'perlin_free':((p,),()),
           'perlin_api_revision':((),(I32,)), 'perlin_api_version':((),(I32,)),
           'perlin_subscriptions':((),(I32,)), 'perlin_subscriptions_lo':((),(I32,)),
           'perlin_subscriptions_hi':((),(I32,)), 'perlin_subscriptions_word':((I32,),(I32,))}
    for n in ('perlin_alloc','perlin_free'):
        require(f.get(n)==known[n],f'reference does not expose expected {n} signature')
    require(any(f.get(n)==known[n] for n in ('perlin_subscriptions','perlin_subscriptions_lo','perlin_subscriptions_word')), 'reference does not expose a recognized subscription function')
    result={}; dispatch=[]
    for n,s in f.items():
        if not n.startswith('perlin_'): continue
        if n in known:
            require(s==known[n],f'unsupported {n} signature: {s}')
            result[n]=n.removeprefix('perlin_')
        elif s[0]==(I32,p,I32) and s[1] in ((),(I32,)) and ('event' in n or 'dispatch' in n):
            dispatch.append(n); result[n]='dispatch_void' if not s[1] else 'dispatch'
        elif n in ('perlin_init','perlin_start','perlin_shutdown','perlin_deinit') and s[0]==() and s[1] in ((),(I32,)):
            action='disable' if n in ('perlin_shutdown','perlin_deinit') else 'enable'
            result[n]=action+('_status' if s[1] else '')
        else:
            raise WasmError(f'unsupported upstream export {n}: {s}; update tools/wasm.py explicitly')
    require(bool(dispatch),'no recognized upstream event dispatcher; inspect upstream runtime before adapting')
    return result

def adapter(mapping):
    # Only recognized upstream functions are emitted. The export macro comes
    # from perlin.h; no C++ SDK code is linked into the generated plugin.
    templates={
        'alloc':'void *{n}(uint32_t nbytes) {{ return pc_alloc(nbytes); }}',
        'free':'void {n}(void *ptr) {{ pc_free(ptr); }}',
        'api_revision':'uint32_t {n}(void) {{ return PERLIN_API_REVISION; }}',
        'api_version':'uint32_t {n}(void) {{ return PERLIN_API_VERSION; }}',
        'subscriptions':'uint32_t {n}(void) {{ return pc_subscriptions_word(0); }}',
        'subscriptions_lo':'uint32_t {n}(void) {{ return pc_subscriptions_word(0); }}',
        'subscriptions_hi':'uint32_t {n}(void) {{ return pc_subscriptions_word(1); }}',
        'subscriptions_word':'uint32_t {n}(uint32_t word) {{ return pc_subscriptions_word(word); }}',
        'dispatch':'uint32_t {n}(uint32_t id, const void *data, uint32_t len) {{ return pc_dispatch(id, data, len); }}',
        'dispatch_void':'void {n}(uint32_t id, const void *data, uint32_t len) {{ (void)pc_dispatch(id, data, len); }}',
        'enable':'void {n}(void) {{ pc_enable(); }}',
        'enable_status':'uint32_t {n}(void) {{ pc_enable(); return 0; }}',
        'disable':'void {n}(void) {{ pc_disable(); }}',
        'disable_status':'uint32_t {n}(void) {{ pc_disable(); return 0; }}',
    }
    out=['/* Generated from the upstream reference module. */','#include "perlin_cs.h"',
         'PERLIN_EXPORT(_initialize) void _initialize(void) {}']
    import re
    for n,t in sorted(mapping.items()):
        require(re.fullmatch(r'perlin_[A-Za-z0-9_]+',n) is not None,'invalid export name')
        out.append('PERLIN_EXPORT('+n+') '+templates[t].format(n=n))
    return '\n'.join(out)+'\n'

def verify(path,reference,bits):
    info=inspect(path); ref=inspect(reference); mapping=contract(reference,bits); p=I64 if bits==64 else I32
    require(len(info['memories'])==1 and info['memories'][0]['bits']==bits,'output memory width mismatch')
    require(not info['memories'][0]['shared'],'Perlin plugins require nonshared linear memory')
    require(info['exports'].get('memory',(None,))[0]==2,'no exported linear memory')
    require(not info['start'] and '_start' not in info['exports'],'expected a reactor, not a command')
    require(info['functions'].get('_initialize')==((),()),'missing reactor initializer')
    require(set(n for n in info['functions'] if n.startswith('perlin_'))==set(mapping),'Perlin export set differs from reference')
    for n in mapping:
        require(info['functions'].get(n)==ref['functions'][n],f'ABI signature mismatch: {n}')
    expected=('perlin','call',0,((I32,p,I32,p,I32),(I32,)))
    require(info['imports']==[expected],'unexpected guest import (only perlin.call is allowed)')
    return {'memory_bits':bits,'imports':[f'{m}.{n}' for m,n,_,_ in info['imports']],
            'exports':{n:{'params':list(s[0]),'results':list(s[1])} for n,s in sorted(info['functions'].items())},
            'reactor':True,'reference_verified':True}

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wasm',type=Path); parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--bits',type=int,choices=[32,64],default=64)
    args=parser.parse_args(); print(json.dumps(verify(args.wasm,args.reference,args.bits),indent=2))
