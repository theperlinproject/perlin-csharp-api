#!/usr/bin/env python3
"""Compile a Perlin C# source file to a core wasm64 (default) or wasm32 reactor."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from compiler import compile_source, CompileError
from wasm import adapter, contract, verify, WasmError

ROOT=Path(__file__).resolve().parents[1]

def run(args):
    print('+', ' '.join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args],check=True)

def sdk_path(path):
    path=Path(path).resolve()
    if (path/'sdk/perlin.h').is_file(): path=path/'sdk'
    if not (path/'perlin.h').is_file() or not (path/'perlin_abi.h').is_file():
        raise ValueError(f'{path}: upstream sdk/perlin.h and sdk/perlin_abi.h not found')
    return path

def probe(sdk,bits,emxx,output):
    # Compile an actual plugin with the upstream C++ SDK only as an ABI oracle.
    # The final module is compiled exclusively from C and links no C++ code.
    source=output.with_suffix('.cpp')
    source.write_text('#include <perlin/perlin.hpp>\n'
                      'class Probe : public perlin::Plugin { public:\n'
                      'void onEnable(perlin::Context&) override { (void)perlin::act::message("ABI probe"); }\n'
                      '};\nPERLIN_REGISTER(Probe)\n',encoding='utf-8')
    run([emxx, '-std=c++23','-O2','-fno-exceptions','-fno-rtti',f'-sMEMORY64={1 if bits==64 else 0}',
         '-sSTANDALONE_WASM=1','--no-entry','-I',sdk,source,'-o',output])
    contract(output,bits)

def build(args):
    sdk=sdk_path(args.api); source=args.source.resolve(); out=args.output.resolve()
    fixture=(sdk/'TEST_FIXTURE_ONLY').exists()
    if fixture and not args.test_fixture:
        raise ValueError('test fixture is not the upstream SDK; provide a real perlin-api checkout')
    out.mkdir(parents=True,exist_ok=True)
    # Keep intermediate files separate from the two files a plugin author installs.
    work=out/'_build'; work.mkdir(exist_ok=True)
    generated=work/'plugin.c'; generated.write_text(compile_source(source.read_text(encoding='utf-8-sig')),encoding='utf-8')
    reference=args.reference.resolve() if args.reference else work/f'upstream-reference-wasm{args.bits}.wasm'
    if args.reference is None:
        probe(sdk,args.bits,args.emxx,reference)
    mapping=contract(reference,args.bits)
    bridge=work/'abi.c'; bridge.write_text(adapter(mapping),encoding='utf-8')
    wasm=out/(args.name+'.wasm'); candidate=work/(args.name+'.wasm')
    # The Clang target controls real pointer width; -m64 on the host does not.
    run([args.clang,f'--target=wasm{args.bits}-unknown-unknown','-std=c11','-O2','-ffreestanding',
         '-fno-builtin','-fwrapv','-ffp-contract=off','-fno-strict-aliasing','-ffunction-sections','-fdata-sections',
         '-Werror=implicit-function-declaration','-Werror=incompatible-pointer-types','-Werror=return-type',
         '-nostdlib','-I',sdk,'-I',ROOT/'native',generated,bridge,ROOT/'native/api.c',ROOT/'native/runtime.c',
         '-Wl,--no-entry','-Wl,--export-memory','-Wl,--gc-sections','-Wl,-z,stack-size=131072','-o',candidate])
    report=verify(candidate,reference,args.bits)
    report['reference_kind']='offline-test-fixture' if fixture else 'upstream-reference'
    report['sdk_header_sha256']=hashlib.sha256((sdk/'perlin_abi.h').read_bytes()).hexdigest()
    report['reference_sha256']=hashlib.sha256(reference.read_bytes()).hexdigest()
    report['source_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
    # Verify a manifest before installing anything into the output directory.
    manifest=args.manifest or source.with_name('plugin.json')
    if manifest.is_file():
        value=json.loads(manifest.read_text(encoding='utf-8'))
        if not isinstance(value,dict): raise ValueError('plugin manifest must be a JSON object')
    else:
        if args.manifest: raise ValueError(f'manifest not found: {manifest}')
        value={'name':args.name,'version':'0.1.0','permissions':[]}
    shutil.copyfile(candidate,wasm)
    (out/(args.name+'.json')).write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    (work/'abi-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f'Built wasm{args.bits}: {wasm} ({wasm.stat().st_size:,} bytes)')
    return wasm

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path); p.add_argument('--bits',type=int,choices=[32,64],default=64)
    p.add_argument('--api',type=Path,default=ROOT/'.deps/perlin-api',help='upstream perlin-api checkout or its sdk directory')
    p.add_argument('--reference',type=Path,help='known-good upstream plugin built for this width; otherwise compile a probe using em++')
    p.add_argument('--clang',default=os.environ.get('PERLIN_CLANG','clang'))
    p.add_argument('--emxx',default=os.environ.get('PERLIN_EMXX','em++'))
    p.add_argument('--output',type=Path); p.add_argument('--name',default=None)
    p.add_argument('--manifest',type=Path)
    p.add_argument('--test-fixture',action='store_true',help=argparse.SUPPRESS)
    args=p.parse_args(); args.name=args.name or args.source.parent.name or args.source.stem
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]+',args.name): p.error('name must use ASCII letters, digits, underscore or hyphen')
    args.output=args.output or ROOT/'build'/f'wasm{args.bits}'/args.name
    try: build(args)
    except (CompileError,WasmError,ValueError,OSError,subprocess.CalledProcessError) as e:
        p.exit(1,f'Build failed: {e}\n')

if __name__=='__main__': main()
