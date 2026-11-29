#!/usr/bin/env python3
"""Prepare the C SDK ABI, then compile real C# via dotnet/Roslyn/NetWasm AOT."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from managed import generate
from core_output import publish_core
from runtime_link import locate_runtime, link_runtime
from normalize import normalize
from wasm import contract, inspect, verify, WasmError

ROOT=Path(__file__).resolve().parents[1]

def run(args):
    print('+',' '.join(str(x) for x in args),flush=True)
    subprocess.run([str(x) for x in args],check=True,cwd=ROOT)

def sdk_path(path):
    path=Path(path).resolve()
    if (path/'sdk/perlin.h').is_file(): path=path/'sdk'
    if not (path/'perlin.h').is_file() or not (path/'perlin_abi.h').is_file():
        raise ValueError(f'{path}: upstream sdk/perlin.h and sdk/perlin_abi.h not found')
    return path

def probe(sdk,bits,emxx,output):
    source=output.with_suffix('.cpp')
    source.write_text('#include <perlin/perlin.hpp>\n'
                      'class Probe : public perlin::Plugin { public:\n'
                      'void onEnable(perlin::Context&) override { (void)perlin::act::message("ABI probe"); }\n'
                      '};\nPERLIN_REGISTER(Probe)\n',encoding='utf-8')
    run([emxx,'-std=c++23','-O2','-fno-exceptions','-fno-rtti',f'-m{bits}',
         '-sSTANDALONE_WASM=1','--no-entry','-I',sdk,source,'-o',output])
    contract(output,bits)

def compile_native(sdk,work,bits,cc,ar,host_symbol,clang=None):
    if not re.fullmatch(r'[A-Za-z_]\w*',host_symbol,re.ASCII): raise ValueError('invalid host linker symbol')
    # emcc supplies the pinned SDK sysroot; explicit clang is also supported
    # for freestanding SDKs/fixture testing. Both use a real target width.
    driver=[clang,f'--target=wasm{bits}-unknown-unknown'] if clang else [cc,f'-m{bits}']
    objects=[]
    for filename in ('api.c','runtime.c','interop.c','events.c','host.c'):
        obj=work/(filename+'.o');objects.append(obj)
        run(driver+['-std=c11','-O2','-ffreestanding','-fno-builtin','-ffunction-sections','-fdata-sections',
                    '-Werror=implicit-function-declaration','-Werror=incompatible-pointer-types','-Werror=return-type',
                    f'-DPERLIN_CS_HOST_SYMBOL={host_symbol}','-I',sdk,'-I',ROOT/'native','-c',ROOT/'native'/filename,'-o',obj])
    archive=work/'libperlin_native.a';archive.unlink(missing_ok=True)
    run([ar,'rcs',archive,*objects]);return archive

def project_for(source):
    source=source.resolve()
    if source.suffix=='.csproj' and source.is_file(): return source
    if source.suffix=='.cs' and source.is_file():
        projects=list(source.parent.glob('*.csproj'))
        if len(projects)==1:return projects[0]
    raise ValueError('specify the plugin .csproj (or a .cs file beside exactly one .csproj)')

def build(args):
    sdk=sdk_path(args.api); project=project_for(args.source); out=args.output.resolve()
    fixture=(sdk/'TEST_FIXTURE_ONLY').exists()
    if fixture and not args.test_fixture: raise ValueError('test fixtures cannot be used to build production plugins')
    work=out/'_build';work.mkdir(parents=True,exist_ok=True)
    for stale in (out/(args.name+'.wasm'),out/(args.name+'.json'),work/'abi-report.json',work/'raw-core.wasm',work/'raw-abi.json',work/'dotnet.log',work/'raw-runtime.wasm',work/'runtime-abi.json',work/'runtime-link-plan.json',work/'runtime-candidates.json',work/'localized-core.wasm',work/'checked-core.wasm'):
        stale.unlink(missing_ok=True)
    reference=args.reference.resolve() if args.reference else work/f'upstream-reference-wasm{args.bits}.wasm'
    if not args.reference:probe(sdk,args.bits,args.emxx,reference)
    mapping=contract(reference,args.bits); sigs=inspect(reference)['functions']
    plugin_type=args.plugin_type or ET.parse(project).findtext('.//PerlinPluginType')
    if not plugin_type: raise ValueError('set <PerlinPluginType>Namespace.Plugin</PerlinPluginType> in the project or --plugin-type')
    generate(work,mapping,sigs,args.bits,plugin_type)
    compile_native(sdk,work,args.bits,args.cc,args.ar,args.host_symbol,args.clang)
    # Roslyn and NetWasm AOT must finish successfully. The SDK's optional
    # component/host packaging is not the Perlin plugin format; handle only
    # the two known post-emission errors, then link the real runtime and package the emitted core.
    raw,packaging=publish_core(args.dotnet,project,work,args.bits,ROOT)
    raw_copy=work/'raw-core.wasm'
    shutil.copyfile(raw,raw_copy)
    (work/'raw-abi.json').write_text(json.dumps(inspect(raw_copy),indent=2)+'\n',encoding='utf-8')
    localized=work/'localized-core.wasm'
    runtime=locate_runtime(raw,work,args.bits)
    link_report=link_runtime(raw_copy,runtime,localized,args.bits,mapping,reference,args.wasm_merge)
    candidate=work/'checked-core.wasm'
    normalize(localized,candidate,reference,mapping,args.bits)
    report=verify(candidate,reference,args.bits)
    manifest=(args.manifest or project.with_name('plugin.json')).resolve()
    value=json.loads(manifest.read_text(encoding='utf-8'))
    if not isinstance(value,dict):raise ValueError('manifest must be a JSON object')
    report.update({'compiler':'Roslyn + NetWasm 0.15.1 AOT','reference_kind':'offline-fixture' if fixture else 'upstream-reference',
                   'sdk_header_sha256':hashlib.sha256((sdk/'perlin_abi.h').read_bytes()).hexdigest(),
                   'reference_sha256':hashlib.sha256(reference.read_bytes()).hexdigest(),
                   'raw_wasm_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
                   'plugin_sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),
                   'plugin_type':plugin_type,
                   'recovered_packaging_diagnostics':packaging,
                   **link_report})
    try:
        report['upstream_git_commit']=subprocess.check_output(['git','-C',str(sdk),'rev-parse','HEAD'],text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.CalledProcessError):
        report['upstream_git_commit']=None
    wasm=out/(args.name+'.wasm');shutil.copyfile(candidate,wasm)
    (out/(args.name+'.json')).write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    (work/'abi-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f'Built real C# wasm{args.bits}: {wasm} ({wasm.stat().st_size:,} bytes)');return wasm

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('--bits',type=int,choices=[32,64],default=64)
    p.add_argument('--api',type=Path,default=ROOT/'.deps/perlin-api')
    p.add_argument('--reference',type=Path,help='known-good upstream-built core module of the same width')
    p.add_argument('--cc',default=os.environ.get('PERLIN_CC','emcc'));p.add_argument('--ar',default=os.environ.get('PERLIN_AR','emar'))
    p.add_argument('--clang',help='optional freestanding Clang driver instead of emcc');p.add_argument('--emxx',default=os.environ.get('PERLIN_EMXX','em++'))
    p.add_argument('--dotnet',default=os.environ.get('DOTNET','dotnet'));p.add_argument('--host-symbol',default='perlin_call',help='upstream C SDK host linker symbol if different from perlin_call')
    p.add_argument('--wasm-merge',default=os.environ.get('PERLIN_WASM_MERGE'),help='Binaryen wasm-merge executable for non-index-preserving diagnostic linking');
    p.add_argument('--plugin-type');p.add_argument('--output',type=Path);p.add_argument('--name');p.add_argument('--manifest',type=Path)
    p.add_argument('--test-fixture',action='store_true',help=argparse.SUPPRESS)
    args=p.parse_args()
    try:
        project=project_for(args.source);args.name=args.name or project.stem.lower()
        if not re.fullmatch(r'[A-Za-z0-9_-]+',args.name): raise ValueError('invalid plugin output name')
        args.output=args.output or ROOT/'build'/f'wasm{args.bits}'/args.name
        build(args)
    except (OSError,ValueError,WasmError,subprocess.CalledProcessError,ET.ParseError) as e:p.exit(1,f'Build failed: {e}\n')

if __name__=='__main__':main()
