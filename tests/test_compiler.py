import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from compiler import compile_source, CompileError
from wasm import inspect, verify, contract


def plugin(body, members=''):
    return 'using Perlin; public static class Plugin { public static void OnEnable() {'+body+'} '+members+' }'

class CompilerTests(unittest.TestCase):
    def test_example(self):
        c=compile_source((ROOT/'examples/Hello/Plugin.cs').read_text(encoding='utf-8'))
        self.assertIn('perlin_decode_event_chat_received',c)
        self.assertIn('pc_player_position',c)
        self.assertIn('PERLIN_EVENT_COMMAND',c)
    def test_utf8_and_nul(self):
        c=compile_source(plugin('Api.Log("é\\0!");'))
        self.assertIn(r'\303\251\000\041", 4u',c)
    def test_short_circuit(self):
        c=compile_source(plugin('if (false && F()) { Api.Log("no"); }','private static bool F() { return true; }'))
        self.assertIn('if (pc_tmp_',c)
        self.assertIn('pc_method_F()',c)
    def test_helpers_loop_and_state(self):
        c=compile_source(plugin('int n = F(3); while (n > 0) { n = n - 1; }','private static int F(int n) { return n + 1; }'))
        self.assertIn('while (true)',c)
    def test_out_and_exact_types(self):
        compile_source(plugin('long n = 0L; Api.Clock(out n);'))
        for bad in ('int n = 0; Api.Clock(out n);','long n = 0;','Api.Log(1);','Api.NotReal();','Api.Clock(0L);'):
            with self.subTest(bad=bad),self.assertRaises(CompileError): compile_source(plugin(bad))
    def test_reject_full_clr_features(self):
        for bad in ('var n = 1;','string n = null;','int[] x = new int[2];','System.Console.WriteLine("x");','Api.Log($"hi");','int x = 1; x++;'):
            with self.subTest(bad=bad),self.assertRaises(CompileError): compile_source(plugin(bad))
    def test_handler_signature(self):
        with self.assertRaises(CompileError): compile_source(plugin('', 'public static void OnTick(int tick) {}'))
    def test_reject_borrowed_static_string(self):
        with self.assertRaises(CompileError): compile_source(plugin('', 'private static string text = "x";'))
    def test_reject_void_as_value(self):
        with self.assertRaises(CompileError): compile_source(plugin('int n = F();','private static void F() {}'))
    def test_reject_bad_integer(self):
        with self.assertRaises(CompileError): compile_source(plugin('int n = 2147483648;'))
    def test_reject_bad_static_initializer(self):
        with self.assertRaises(CompileError): compile_source(plugin('', 'private static int x = 1 + 2;'))

@unittest.skipUnless(shutil.which('clang') and shutil.which('wasm-ld'),'Clang WebAssembly target and LLD required')
class FixtureBuildTests(unittest.TestCase):
    def test_both_memory_widths(self):
        with tempfile.TemporaryDirectory() as td:
            temp=pathlib.Path(td); sdk=ROOT/'tests/fixture'
            for bits in (32,64):
                with self.subTest(bits=bits):
                    ref=temp/f'ref{bits}.wasm'; out=temp/str(bits)
                    subprocess.run(['clang',f'--target=wasm{bits}-unknown-unknown','-nostdlib','-ffreestanding','-O2',str(sdk/'reference.c'),'-Wl,--no-entry','-Wl,--export-memory','-o',str(ref)],check=True)
                    subprocess.run([sys.executable,str(ROOT/'tools/build.py'),str(ROOT/'examples/Hello/Plugin.cs'),'--api',str(sdk),'--test-fixture','--reference',str(ref),'--bits',str(bits),'--output',str(out),'--name','hello'],check=True)
                    report=verify(out/'hello.wasm',ref,bits)
                    self.assertEqual(report['memory_bits'],bits)
                    self.assertEqual(report['imports'],['perlin.call'])
                    self.assertEqual(inspect(out/'hello.wasm')['memories'][0]['bits'],bits)
                    self.assertIn('perlin_event',contract(ref,bits))
                    if bits==32 and shutil.which('node'):
                        subprocess.run(['node',str(ROOT/'tests/smoke_node.cjs'),str(out/'hello.wasm')],check=True)

if __name__=='__main__': unittest.main()
