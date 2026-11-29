"""Regression for the reported NetWasm 0.15.1 CI packaging failures."""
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
from core_output import select_emitted_core, publish_core
from terminal import (TERMINAL_MODULE, TERMINAL_NAME, localize, find_merger,
                      trap_module)
from wasm import I32,I64, inspect, contract, verify, adapter, WasmError
from normalize import normalize, leb, name, section

NW1009="/runner/netwasm.targets(569,5): error : NW1009: a plain core module imports only its world's functions, but it imports 'netwasm.host.v1#report_terminal_exception_v2' [Hello.csproj]"
NW1010="/runner/netwasm.targets(569,5): error : NW1010: wasm64 component packaging is unavailable because the current stable component encoder supports only the cm32p2 producer ABI; use wasm32 for component output or emit a wasm64 core module until a compatible memory64 component toolchain is available [Hello.csproj]"

class CoreOutputTests(unittest.TestCase):
    def test_reported_errors_and_success(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=root/'artifacts';a.mkdir();p=root/'publish';p.mkdir()
            raw=a/'Hello.core.wasm';raw.write_bytes(b'\0asm\x01\0\0\0')
            base=f'NetWasm: Managed compilation completed. (0.6s elapsed)\nNetWasm: Wrote {raw}.\n'
            for bits,err,code in ((32,NW1009,'NW1009'),(64,NW1010,'NW1010')):
                with self.subTest(bits=bits):
                    self.assertEqual(select_emitted_core(base+err+'\n'+err,1,bits,a,p,root),(raw,[code]))
            self.assertEqual(select_emitted_core(base,0,64,a,p,root),(raw,[]))
            # Other compiler, linker, restore and packaging failures cannot be swallowed.
            for err in ('error CS1002: ; expected', 'error : NW1012: native linker failed',
                        "error : NW1009: a plain core module imports only its world's functions, but it imports 'other#call'",
                        NW1009+'\nerror CS1002: ; expected', NW1010):
                with self.subTest(error=err):
                    with self.assertRaises(WasmError):select_emitted_core(base+err,1,32,a,p,root)
            with self.assertRaises(WasmError):select_emitted_core(f'NetWasm: Wrote {raw}.\n'+NW1009,1,32,a,p,root)
            stale=root/'Hello.core.wasm';stale.write_bytes(raw.read_bytes())
            with self.assertRaises(WasmError):select_emitted_core(base.replace(str(raw),str(stale))+NW1009,1,32,a,p,root)
            raw.unlink()
            with self.assertRaises(WasmError):select_emitted_core(base+NW1009,1,32,a,p,root)
            self.assertEqual(select_emitted_core(base.replace(str(raw),str(stale))+NW1009,1,32,a,p,root,[stale]),(stale,['NW1009']))
            with self.assertRaises(WasmError):select_emitted_core(base.replace(str(raw),str(stale))+NW1009,2,32,a,p,root,[stale])

    @unittest.skipIf(os.name=='nt','executable shebang fixture is POSIX-only')
    def test_publish_subprocess_with_known_error(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);project=root/'Hello.csproj';project.write_text('<Project/>')
            for bits,diagnostic,code in ((32,NW1009,'NW1009'),(64,NW1010,'NW1010')):
                dotnet=root/'fake-dotnet';dotnet.write_text('#!/usr/bin/env python3\n'
                    'import sys,pathlib\n'
                    'assert "-p:NetWasmRawWasm=true" in sys.argv\n'
                    'a=pathlib.Path(sys.argv[sys.argv.index("--artifacts-path")+1]);p=a/"Hello.core.wasm"\n'
                    'p.write_bytes('+repr(tiny_guest(bits))+')\n'
                    'print("NetWasm: Managed compilation completed. (0.6s elapsed)")\n'
                    'print(f"NetWasm: Wrote {p}.")\n'
                    'print('+repr(diagnostic)+')\n'
                    'sys.exit(1)\n')
                dotnet.chmod(0o755)
                work=root/str(bits);work.mkdir()
                raw,recovered=publish_core(dotnet,project,work,bits,root)
                self.assertEqual(recovered,[code]);self.assertIn(diagnostic,(work/'dotnet.log').read_text())
                self.assertEqual(inspect(raw)['memories'][0]['bits'],bits)
                self.assertEqual(localize(raw,work/'fixed.wasm',bits),'index-preserving-trap')


def tiny_guest(bits, reverse=False, unknown=False):
    """Binary module with two imports in either order, real calls and memory."""
    ptr=I64 if bits==64 else I32
    def ftype(params,results):return b'\x60'+leb(len(params))+bytes(params)+leb(len(results))+bytes(results)
    types=section(1,leb(3)+ftype([I32,ptr,I32,ptr,I32],[I32])+ftype([ptr,I32],[])+ftype([],[]))
    host=name('perlin')+name('call')+b'\x00\x00'
    terminal=name(TERMINAL_MODULE)+name('unknown' if unknown else TERMINAL_NAME)+b'\x00\x01'
    imp=section(2,leb(2)+(terminal+host if reverse else host+terminal))
    functions=section(3,leb(2)+b'\x02\x02')
    memory=section(5,b'\x01'+bytes([4 if bits==64 else 0])+b'\x01')
    exports=section(7,leb(3)+name('memory')+b'\x02\x00'+name('call_host')+b'\x00\x02'+name('call_terminal')+b'\x00\x03')
    pc=b'\x42\x00' if bits==64 else b'\x41\x00'
    a=b'\x00\x41\x07'+pc+b'\x41\x00'+pc+b'\x41\x00\x10'+bytes([1 if reverse else 0])+b'\x1a\x0b'
    b=b'\x00'+pc+b'\x41\x2a\x10'+bytes([0 if reverse else 1])+b'\x0b'
    return b'\0asm\x01\0\0\0'+types+imp+functions+memory+exports+section(10,leb(2)+leb(len(a))+a+leb(len(b))+b)


class TerminalTests(unittest.TestCase):
    def exercise(self,bits,reverse=False):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);raw=root/'raw.wasm';raw.write_bytes(tiny_guest(bits,reverse));out=root/'out.wasm'
            method=localize(raw,out,bits)
            self.assertEqual(method,'binaryen-trap-link' if reverse else 'index-preserving-trap')
            self.assertEqual(len(inspect(out)['imports']),1)
            self.assertEqual(inspect(out)['functions'],inspect(raw)['functions'])
            if importlib.util.find_spec('wasmtime'):
                import wasmtime as w
                cfg=w.Config();cfg.wasm_memory64=True
                if hasattr(type(cfg),'wasm_exceptions'):cfg.wasm_exceptions=True
                engine=w.Engine(cfg);store=w.Store(engine);calls=[]
                module=w.Module.from_file(engine,str(out));p=w.ValType.i64() if bits==64 else w.ValType.i32();i=w.ValType.i32()
                host=w.Func(store,w.FuncType([i,p,i,p,i],[i]),lambda *args: calls.append(args) or 0)
                instance=w.Instance(store,module,[host]);exp=instance.exports(store)
                exp['call_host'](store);self.assertEqual(calls[0][0],7)
                with self.assertRaises(w.Trap):exp['call_terminal'](store)
            elif shutil.which('node'):
                node_flags=['--experimental-wasm-memory64'] if bits==64 else []
                if bits==64 and 'experimental-wasm-memory64' not in subprocess.check_output(['node','--v8-options'],text=True):
                    return
                subprocess.run(['node',*node_flags,'-e',"const fs=require('fs'),a=require('assert/strict');let calls=0;const e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[1])),{perlin:{call:(op)=>{a.equal(op,7);calls++;return 0;}}}).exports;e.call_host();a.equal(calls,1);a.throws(()=>e.call_terminal(),WebAssembly.RuntimeError);",str(out)],check=True)
    def test_both_widths_host_first(self):
        for bits in (32,64):
            with self.subTest(bits=bits):self.exercise(bits)
    @unittest.skipUnless(find_merger(),'Binaryen wasm-merge unavailable locally')
    def test_both_widths_reporter_first(self):
        for bits in (32,64):
            with self.subTest(bits=bits):self.exercise(bits,True)
    def test_unknown_import_is_fatal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);raw=root/'raw.wasm';raw.write_bytes(tiny_guest(32,unknown=True))
            with self.assertRaises(WasmError):localize(raw,root/'out.wasm',32)
    def test_shim_is_memoryless_and_typed(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'shim.wasm';sig=((I32,I64),());path.write_bytes(trap_module(sig));info=inspect(path)
            self.assertEqual(info['imports'],[]);self.assertEqual(info['memories'],[]);self.assertEqual(info['functions'][TERMINAL_NAME],sig)
    def test_full_bridge_terminal_localization(self):
        clang=os.environ.get('PERLIN_CLANG','clang')
        fixture=ROOT/'tests/fixture'
        with tempfile.TemporaryDirectory() as td:
            for bits in (32,64):
                with self.subTest(bits=bits):
                    work=Path(td)/str(bits);work.mkdir()
                    flags=[clang,f'--target=wasm{bits}-unknown-unknown','-nostdlib','-Wl,--no-entry','-Wl,--export-memory','-O2','-ffreestanding','-fno-builtin','-I',str(fixture),'-I',str(ROOT/'native')]
                    ref=work/'reference.wasm';subprocess.run([*flags,str(fixture/'reference.c'),'-o',str(ref)],check=True)
                    mapping=contract(ref,bits);glue=work/'abi.c';glue.write_text(adapter(mapping))
                    src=[ROOT/'native'/n for n in ('api.c','events.c','runtime.c','interop.c')]+[glue,fixture/'callbacks.c',fixture/'terminal.c']
                    raw=work/'bridge.wasm';subprocess.run([*flags,*map(str,src),'-o',str(raw)],check=True)
                    self.assertIn((TERMINAL_MODULE,TERMINAL_NAME),[(x[0],x[1]) for x in inspect(raw)['imports']])
                    # Linker usually orders the host call before the diagnostic
                    # in this fixture; reversed order is independently covered.
                    if inspect(raw)['imports'][0][:2]==(TERMINAL_MODULE,TERMINAL_NAME) and not find_merger():
                        self.skipTest('linker ordered diagnostic first; Binaryen unavailable')
                    localized=work/'localized.wasm';localize(raw,localized,bits)
                    final=work/'final.wasm';normalize(localized,final,ref,mapping,bits);verify(final,ref,bits)
                    if bits==32 and shutil.which('node'):
                        subprocess.run(['node',str(ROOT/'tests/smoke_node.cjs'),str(final)],check=True)
                        subprocess.run(['node','-e',"const fs=require('fs'),a=require('assert/strict');const e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[1])),{perlin:{call:()=>0}}).exports;a.throws(()=>e.test_terminal_trap(),WebAssembly.RuntimeError);",str(final)],check=True)
                    if importlib.util.find_spec('wasmtime'):
                        subprocess.run([sys.executable,str(ROOT/'tests/smoke.py'),str(final),'--bits',str(bits),'--reference',str(ref)],check=True)

if __name__=='__main__':unittest.main()
