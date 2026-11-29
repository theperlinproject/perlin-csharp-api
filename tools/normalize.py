"""Normalize only names in the import/export sections of a scalar core module.

No instruction, memory declaration, function type, index or startup code is
rewritten. Unknown imports, ambiguous aliases or mismatches are fatal.
"""
from pathlib import Path
from wasm import Reader, inspect, require, I32, I64
from managed import kebab

def leb(n):
    out=bytearray()
    while n>=128:
        out.append((n&127)|128); n>>=7
    out.append(n); return bytes(out)

def name(s):
    b=s.encode('utf-8'); return leb(len(b))+b

def section(sid, payload): return bytes([sid])+leb(len(payload))+payload

def aliases(n,bits):
    # The core WIT adapter may use the legacy flat or canonical prefixed name.
    k=kebab(n)
    return {n,k,f'cm{bits}p2|{k}',f'cm{bits}p2||{k}',f'cm{bits}p3|{k}',f'cm{bits}p3||{k}'}

def normalize(source,dest,reference,mapping,bits):
    info=inspect(source); ref=inspect(reference); p=I64 if bits==64 else I32
    expected_sig=((I32,p,I32,p,I32),(I32,))
    require(len(info['imports'])==1,'managed core module requires extra imports; cannot load in Perlin: '+str(info['imports']))
    mod,fn,kind,sig=info['imports'][0]
    allowed_modules={'perlin',f'cm{bits}p2|perlin',f'cm{bits}p3|perlin'}
    require(mod in allowed_modules and fn=='call' and kind==0 and sig==expected_sig,
            f'unexpected physical import {mod}.{fn}: {sig}')
    require(not info['start'] and '_start' not in info['exports'], 'compiler emitted a command or a start section, not a Perlin reactor')
    replacements={}
    for n in mapping:
        options=[k for k in info['functions'] if k in aliases(n,bits) and info['functions'][k]==ref['functions'][n]]
        require(len(options)==1,f'expected one export for {n}, found {options}; inspect compiler output')
        replacements[options[0]]=n
    # Prefer a real compiler-generated reactor initializer if available. A
    # scalar WIT export named initialize is otherwise the generated entry point.
    if '_initialize' in info['exports']:
        require(info['functions'].get('_initialize')==((),()),'incorrect compiler initializer signature')
    else:
        options=[k for k in info['functions'] if k in aliases('initialize',bits) and info['functions'][k]==((),())]
        require(len(options)==1,f'no unambiguous reactor initialization export: {options}')
        replacements[options[0]]='_initialize'
    if 'memory' not in info['exports']:
        mem=[n for n,(k,_) in info['exports'].items() if k==2]
        require(len(mem)==1,'compiler did not export exactly one memory')
        replacements[mem[0]]='memory'
    # Preserve all other exports and every non-name byte of the module.
    r=Reader(Path(source).read_bytes()); out=bytearray(r.take(8))
    while not r.done():
        sid=r.byte(); payload=bytes(r.take(r.uleb()))
        if sid==2:
            s=Reader(payload); require(s.uleb()==1,'unexpected import count')
            s.name();s.name(); tail=bytes(s.take(len(s.data)-s.i))
            payload=leb(1)+name('perlin')+name('call')+tail
        elif sid==7:
            s=Reader(payload); count=s.uleb(); b=bytearray(leb(count)); seen=set()
            for _ in range(count):
                old=s.name(); new=replacements.get(old,old); kind=s.byte(); idx=s.uleb()
                require(new not in seen,f'alias collision: {new}');seen.add(new)
                b.extend(name(new)+bytes([kind])+leb(idx))
            require(s.done(),'malformed export section');payload=bytes(b)
        out.extend(section(sid,payload))
    Path(dest).write_bytes(out)
