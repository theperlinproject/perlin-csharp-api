"""The reported runtime.initialize import must be linked to real code.

These deliberately tiny two-module fixtures are NOT NetWasm or Perlin.
They verify shared-memory resolution, callbacks, init sequencing and strict
rejection of missing runtime symbols on both pointer widths.
"""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from wasm import I32,I64,inspect,WasmError
from normalize import name,leb,section
from runtime_link import (RUNTIME,APP,CORE_RUNTIME,locate_runtime,link_plan,
                          rewrite_names,prepare_reactor,link_runtime,find_optimizer,shared_memory_plan,MEMORY_OWNER)
from terminal import TERMINAL_MODULE,TERMINAL_NAME,find_merger

HEADER=b'\0asm\x01\0\0\0'
def vec(parts):return leb(len(parts))+b''.join(parts)
def ft(params,results=()):return b'\x60'+vec([bytes([p]) for p in params])+vec([bytes([p]) for p in results])
def imp(m,n,d):return name(m)+name(n)+d
def exp(n,k,i):return name(n)+bytes([k])+leb(i)
def func_import(m,n,t):return imp(m,n,b'\x00'+leb(t))
def code(body):return leb(len(body)+1)+b'\x00'+body

def modules(bits):
    ptr=I64 if bits==64 else I32
    # Guest imports both the runtime initialize function AND its memory;
    # runtime calls back into the guest. The real runtime initialize must
    # execute a write and a callback; a no-op stub cannot pass this test.
    lim=bytes([4 if bits==64 else 0])+b'\x01'
    types=vec([ft([I32,ptr,I32,ptr,I32],[I32]),ft([ptr,I32,I32]),ft([]),ft([ptr,I32])])
    pc=(b'\x42' if bits==64 else b'\x41')
    imports=vec([func_import('perlin','call',0),func_import(RUNTIME,'initialize',1),
                 imp(RUNTIME,'memory',b'\x02'+lim),func_import(TERMINAL_MODULE,TERMINAL_NAME,3)])
    # import function indices 0=host,1=runtime initialize,2=terminal.
    guest_init=pc+b'\x10\x41\x2a\x41\x07\x10\x01\x0b'
    callback=b'\x41\x07'+pc+b'\x00\x41\x00'+pc+b'\x00\x41\x00\x10\x00\x1a\x0b'
    g=HEADER+section(1,types)+section(2,imports)+section(3,vec([b'\x02',b'\x02',b'\x02']))
    g+=section(7,vec([exp('initialize',0,3),exp('managed_callback',0,4),exp('memory',2,0),exp('perlin_test',0,5)]))
    g+=section(10,vec([code(guest_init),code(callback),code(pc+b'\x00\x41\x01\x10\x02\x0b')]))
    # Runtime constructor sets byte 0, initialize(ptr,value,unused) writes
    # the value at ptr and calls the managed callback. A start section sets
    # byte 1. These three effects test ordering, not just existence.
    def store_at(address,value):return pc+bytes([address])+b'\x41'+bytes([value])+b'\x3a\x00\x00'
    r=HEADER+section(1,types)+section(2,vec([func_import('netwasm.managed.v1','managed_callback',2)]))
    r+=section(3,vec([b'\x01',b'\x02',b'\x02']))+section(5,vec([lim]))
    r+=section(7,vec([exp('initialize',0,1),exp('_initialize',0,2),exp('memory',2,0)]))
    r+=section(8,leb(3))
    r+=section(10,vec([code(b'\x20\x00\x20\x01\x3a\x00\x00\x10\x00\x0b'),
                       code(store_at(0,11)+b'\x0b'),code(store_at(1,12)+b'\x0b')]))
    return g,r

class RuntimeTests(unittest.TestCase):
    def test_discovery_and_bidirectional_link_plan(self):
        for bits in (32,64):
            with self.subTest(bits=bits), tempfile.TemporaryDirectory() as td:
                work=Path(td);artifacts=work/'dotnet-artifacts';artifacts.mkdir()
                g,r=modules(bits);raw=artifacts/'Hello.core.wasm';runtime=artifacts/'Hello.runtime.wasm'
                raw.write_bytes(g);runtime.write_bytes(r)
                # A second byte-identical published copy is not ambiguous.
                pub=work/'publish';pub.mkdir();(pub/'runtime.wasm').write_bytes(r)
                self.assertIn(locate_runtime(raw,work,bits),(runtime,pub/'runtime.wasm'))
                gi,ri=inspect(raw),inspect(runtime)
                gm,rm,renames,reporter,unresolved=link_plan(gi,ri,bits)
                self.assertEqual(gm[(RUNTIME,'initialize')],(CORE_RUNTIME,renames['initialize']))
                self.assertEqual(gm[(RUNTIME,'memory')],(CORE_RUNTIME,renames['memory']))
                self.assertEqual(rm[('netwasm.managed.v1','managed_callback')],(APP,'managed_callback'))
                self.assertEqual(reporter,((I64 if bits==64 else I32,I32),()))
                self.assertEqual(unresolved,[])
                rewrite_names(raw,work/'guest-renamed.wasm',imports=gm)
                rewrite_names(runtime,work/'runtime-renamed.wasm',imports=rm,exports=renames)
                renamed=inspect(work/'guest-renamed.wasm');self.assertEqual(renamed['functions'],gi['functions'])
                self.assertEqual(renamed['memories'],gi['memories'])
                self.assertEqual(inspect(work/'runtime-renamed.wasm')['functions'][renames['initialize']],ri['functions']['initialize'])
                # Wrong-width and missing runtime must stop the build.
                runtime.write_bytes(modules(64 if bits==32 else 32)[1]);(pub/'runtime.wasm').unlink()
                with self.assertRaises(WasmError):locate_runtime(raw,work,bits)
                with self.assertRaises(WasmError):link_plan(gi,inspect(runtime),bits)
                runtime.unlink()
                with self.assertRaises(WasmError):locate_runtime(raw,work,bits)
                # A stale runtime outside the isolated invocation is not used.
                (work/'stale.wasm').write_bytes(r)
                with self.assertRaises(WasmError):locate_runtime(raw,work,bits)
    def test_external_shared_memory_and_conflicts(self):
        for bits in (32,64):
            with self.subTest(bits=bits),tempfile.TemporaryDirectory() as td:
                work=Path(td);g,r=modules(bits);raw=work/'guest.wasm';runtime=work/'runtime.wasm';raw.write_bytes(g);runtime.write_bytes(r)
                gi,ri=inspect(raw),inspect(runtime)
                gm,rm,re,_,_=link_plan(gi,ri,bits)
                self.assertIsNone(shared_memory_plan(gi,ri,bits,gm,rm,re))
                # Both cores import the one shared host resource; use the
                # larger minimum and tighter maximum without changing width.
                ri['imports'].append(('env','memory',2,None))
                ri['memories'][0].update(minimum=3,maximum=10)
                gi['memories'][0].update(minimum=2,maximum=8)
                owner=shared_memory_plan(gi,ri,bits,gm,rm,re)
                self.assertEqual(gm[(RUNTIME,'memory')][0],MEMORY_OWNER)
                self.assertEqual(rm[('env','memory')][0],MEMORY_OWNER)
                f=work/'memory.wasm';f.write_bytes(owner)
                self.assertEqual(inspect(f)['memories'],[{'bits':bits,'minimum':3,'maximum':8,'shared':False}])
                gi['memories'][0]['maximum']=2
                with self.assertRaises(WasmError):shared_memory_plan(gi,ri,bits,gm,rm,re)
                gi,ri=inspect(raw),inspect(runtime)
                gi['imports']=[e for e in gi['imports'] if e[2]!=2]
                with self.assertRaises(WasmError):shared_memory_plan(gi,ri,bits,gm,rm,re)
    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_reactor_preserves_start_and_ctor(self):
        # Exercise the binary wrapper independently of the unavailable merger.
        for bits in (32,64):
            with self.subTest(bits=bits),tempfile.TemporaryDirectory() as td:
                work=Path(td);ptr=I64 if bits==64 else I32;pc=b'\x42' if bits==64 else b'\x41'
                data=HEADER+section(1,vec([ft([])]))+section(3,vec([b'\x00']*3))+section(5,vec([bytes([4 if bits==64 else 0])+b'\x01']))
                data+=section(7,vec([exp('memory',2,0),exp('initialize',0,0),exp('ctor',0,1)]))+section(8,leb(2))
                data+=section(10,vec([code(pc+bytes([i])+b'\x41'+bytes([i+1])+b'\x3a\x00\x00\x0b') for i in range(3)]))
                raw=work/'raw.wasm';raw.write_bytes(data);dst=work/'reactor.wasm';n=prepare_reactor(raw,dst,'initialize','ctor')
                self.assertFalse(inspect(dst)['start'])
                flags=['--experimental-wasm-memory64'] if bits==64 else []
                subprocess.run(['node',*flags,'-e',"const fs=require('fs'),a=require('assert/strict');const e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[1]))).exports;const m=new Uint8Array(e.memory.buffer);a.deepEqual([...m.slice(0,3)],[0,0,0]);e[process.argv[2]]();a.deepEqual([...m.slice(0,3)],[1,2,3]);",str(dst),n],check=True)
    @unittest.skipUnless(find_merger() and find_optimizer(find_merger()),'Binaryen merger/optimizer unavailable locally')
    def test_real_binaryen_runtime_link_both_widths(self):
        for bits in (32,64):
            with self.subTest(bits=bits),tempfile.TemporaryDirectory() as td:
                work=Path(td);g,r=modules(bits);raw=work/'managed.wasm';runtime=work/'runtime.wasm';raw.write_bytes(g);runtime.write_bytes(r)
                dest=work/'linked.wasm'
                report=link_runtime(raw,runtime,dest,bits,{'perlin_test':'test'},raw)
                self.assertEqual(report['runtime_link'],'application-specific-binaryen-merge')
                info=inspect(dest);self.assertEqual(set(info['exports']),{'_initialize','memory','perlin_test'})
                self.assertEqual(info['memories'][0]['bits'],bits);self.assertEqual(len(info['imports']),1)
                if importlib.util.find_spec('wasmtime'):
                    import wasmtime as w
                    c=w.Config();c.wasm_memory64=True;engine=w.Engine(c);store=w.Store(engine)
                    ptr=w.ValType.i64() if bits==64 else w.ValType.i32();i=w.ValType.i32();calls=[]
                    host=w.Func(store,w.FuncType([i,ptr,i,ptr,i],[i]),lambda *args:calls.append(args[0]) or 0)
                    e=w.Instance(store,w.Module.from_file(engine,str(dest)),[host]).exports(store)
                    self.assertEqual(bytes(e['memory'].read(store,0,2)),b'\0\0')
                    e['_initialize'](store)
                    self.assertEqual(bytes(e['memory'].read(store,0,2)),bytes([11,12]))
                    self.assertEqual(bytes(e['memory'].read(store,16,17)),bytes([42]));self.assertEqual(calls,[7])
                    with self.assertRaises(w.Trap):e['perlin_test'](store)

if __name__=='__main__':unittest.main()
