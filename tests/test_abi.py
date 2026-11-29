"""Offline ABI regression; never substitutes for the real NetWasm compile."""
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
from wasm import contract, adapter, inspect, verify, WasmError
from managed import generate
from normalize import normalize

CLANG=os.environ.get('PERLIN_CLANG','clang')
FIX=ROOT/'tests/fixture'

class AbiTests(unittest.TestCase):
    def test_both_widths(self):
        with tempfile.TemporaryDirectory() as td:
            for bits in (32,64):
                with self.subTest(bits=bits):
                    work=Path(td)/str(bits);work.mkdir()
                    flags=[CLANG,f'--target=wasm{bits}-unknown-unknown','-nostdlib','-Wl,--no-entry','-Wl,--export-memory','-O2','-ffreestanding','-fno-builtin','-I',str(FIX),'-I',str(ROOT/'native')]
                    ref=work/'reference.wasm'
                    subprocess.run([*flags,str(FIX/'reference.c'),'-o',str(ref)],check=True)
                    split=work/'split.wasm'
                    subprocess.run([*flags,'-DTEST_SPLIT_ONLY',str(FIX/'reference.c'),'-o',str(split)],check=True)
                    splitmap=contract(split,bits)
                    self.assertEqual(splitmap['perlin_subscriptions_hi'],'subscriptions_hi')
                    self.assertEqual(splitmap['perlin_subscriptions_lo'],'subscriptions_lo')
                    mapping=contract(ref,bits)
                    self.assertEqual(mapping['perlin_subscriptions_hi'],'subscriptions_hi')
                    self.assertEqual(mapping['perlin_subscriptions_lo'],'subscriptions_lo')
                    generate(work,mapping,inspect(ref)['functions'],bits,'Hello.Plugin')
                    cs=(work/'Guest.g.cs').read_text(); wit=(work/'wit/guest.wit').read_text()
                    self.assertIn('PerlinSubscriptionsHi() { return Native.Subscriptions(1); }',cs)
                    self.assertIn('PerlinSubscriptionsLo() { return Native.Subscriptions(0); }',cs)
                    self.assertIn(f'input: u{bits}',wit)
                    self.assertIn('#nullable enable',cs)
                    glue=work/'abi.c';glue.write_text(adapter(mapping))
                    src=[ROOT/'native'/name for name in ('api.c','events.c','runtime.c','interop.c')]+[glue,FIX/'callbacks.c']
                    raw=work/'bridge.wasm'
                    subprocess.run([*flags,*map(str,src),'-o',str(raw)],check=True)
                    report=verify(raw,ref,bits); self.assertEqual(report['memory_bits'],bits)
                    out=work/'normalized.wasm';normalize(raw,out,ref,mapping,bits);verify(out,ref,bits)
                    with self.assertRaises(WasmError):verify(out,ref,64 if bits==32 else 32)
                    if bits==32 and shutil.which('node'):
                        subprocess.run(['node',str(ROOT/'tests/smoke_node.cjs'),str(out)],check=True)
                    if importlib.util.find_spec('wasmtime'):
                        subprocess.run([sys.executable,str(ROOT/'tests/smoke.py'),str(out),'--reference',str(ref),'--bits',str(bits)],check=True)
                    # High-word event regression: move command from event 10 to
                    # event 40 in a copied fixture, and check high bit 8.
                    high=work/'high-sdk';shutil.copytree(FIX,high)
                    h=high/'perlin_abi.h';h.write_text(h.read_text().replace('#define PERLIN_EVENT_COMMAND 10','#define PERLIN_EVENT_COMMAND 40'))
                    highout=work/'high.wasm'
                    subprocess.run([*flags[:6],'-ffreestanding','-fno-builtin','-I',str(high),'-I',str(ROOT/'native'),*map(str,src),'-o',str(highout)],check=True)
                    verify(highout,ref,bits)
                    if bits==32 and shutil.which('node'):
                        subprocess.run(['node','-e',"const fs=require('fs'),a=require('assert/strict');const e=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[1])),{perlin:{call:()=>0}}).exports;a.equal(e.perlin_subscriptions_hi(),256);a.equal(e.perlin_subscriptions_word(1),256);a.equal(e.perlin_subscriptions_lo()&1024,0);",str(highout)],check=True)

if __name__=='__main__':unittest.main()
