"""Resolve the one known NetWasm terminal-error hook inside the guest.

An unhandled managed exception is terminal; Perlin has no NetWasm host to
receive its report. The replacement deliberately traps (never returns a fake
success). The exact function type is read from the compiler output. Every
other host import is still rejected. No managed code is translated to C.
"""
import os
from pathlib import Path
import shutil
import subprocess

from normalize import leb, name, section
from wasm import I32, I64, Reader, inspect, require, WasmError

TERMINAL_MODULE = 'netwasm.host.v1'
TERMINAL_NAME = 'report_terminal_exception_v2'


def host_import(entry, bits):
    p = I64 if bits == 64 else I32
    module, function, kind, sig = entry
    return (module in {'perlin', f'cm{bits}p2|perlin', f'cm{bits}p3|perlin'}
            and function == 'call' and kind == 0
            and sig == ((I32,p,I32,p,I32),(I32,)))


def check_imports(info, bits):
    terminal = []
    host = []
    for entry in info['imports']:
        module, function, kind, sig = entry
        if host_import(entry,bits):
            host.append(entry)
        elif (module,function)==(TERMINAL_MODULE,TERMINAL_NAME):
            require(kind==0 and sig is not None, 'NetWasm terminal reporter must be a function')
            # The reporter carries scalar diagnostic data; a trap is valid
            # for any such result shape, but not arbitrary reference ABIs.
            require(all(t in (I32,I64,0x7d,0x7c) for t in sig[0]+sig[1]),
                    f'unsupported terminal reporter signature: {sig}')
            terminal.append(entry)
        else:
            raise WasmError(f'unknown compiler host import: {module}.{function}: {sig}')
    require(len(host)==1 and len(terminal)<=1,
            'expected precisely one Perlin host call and at most one terminal reporter')
    return terminal[0] if terminal else None


def index_stable_trap(source, dest):
    """Replace the final function import with first local function.

    In the [host, terminal] order the replacement occupies exactly the same
    function index. Every existing call/ref.func/element/export is untouched.
    Only the import, function-declaration, and code vectors change.
    """
    r=Reader(Path(source).read_bytes()); header=bytes(r.take(8))
    require(header==b'\0asm\x01\0\0\0', 'expected core module')
    out=bytearray(header); terminal_type=None; seen=set()
    while not r.done():
        sid=r.byte(); payload=bytes(r.take(r.uleb()))
        if sid in (2,3,10):
            require(sid not in seen, 'duplicate core section')
            seen.add(sid)
            s=Reader(payload); count=s.uleb()
            if sid==2:
                require(count==2,'unexpected number of imports')
                first_start=s.i
                m,n,kind=s.name(),s.name(),s.byte(); require(kind==0,'host import is not a function'); s.uleb()
                first=bytes(s.data[first_start:s.i])
                m,n,kind=s.name(),s.name(),s.byte()
                require((m,n,kind)==(TERMINAL_MODULE,TERMINAL_NAME,0),'terminal hook must be final import')
                terminal_type=s.uleb();require(s.done(),'invalid import section')
                payload=leb(1)+first
            elif sid==3:
                require(terminal_type is not None, 'missing terminal function type')
                payload=leb(count+1)+leb(terminal_type)+bytes(s.data[s.i:])
            else:
                # 0 local groups; unreachable; end. A trap has the Wasm
                # polymorphic stack type and cannot return to its caller.
                body=b'\x00\x00\x0b'
                payload=leb(count+1)+leb(len(body))+body+bytes(s.data[s.i:])
        out.extend(section(sid,payload))
    require(seen=={2,3,10}, 'expected an executable core with import, function and code sections')
    Path(dest).write_bytes(out)


def trap_module(signature):
    """A memoryless, import-free, typed reporter replacement for wasm-merge."""
    params,results=signature
    t=b'\x60'+leb(len(params))+bytes(params)+leb(len(results))+bytes(results)
    body=b'\x00\x00\x0b'
    return (b'\0asm\x01\0\0\0'+section(1,leb(1)+t)+section(3,b'\x01\x00')
            +section(7,leb(1)+name(TERMINAL_NAME)+b'\x00\x00')
            +section(10,leb(1)+leb(len(body))+body))


def strip_reporter_export(source,dest):
    """Remove only the added shim's public export (keep its internal calls)."""
    r=Reader(Path(source).read_bytes());out=bytearray(r.take(8))
    while not r.done():
        sid=r.byte();payload=bytes(r.take(r.uleb()))
        if sid==7:
            s=Reader(payload);items=[];removed=0
            for _ in range(s.uleb()):
                start=s.i;n=s.name();kind=s.byte();s.uleb()
                if n==TERMINAL_NAME:
                    require(kind==0,'terminal shim export is not a function');removed+=1
                else:items.append(bytes(s.data[start:s.i]))
            require(s.done() and removed==1,'wasm-merge did not export exactly one shim')
            payload=leb(len(items))+b''.join(items)
        out.extend(section(sid,payload))
    Path(dest).write_bytes(out)


def find_merger(override=None):
    if override:
        return str(override)
    found=shutil.which('wasm-merge')
    if found:return found
    for root in (os.environ.get('BINARYEN_ROOT'),):
        if root:
            for exe in ('wasm-merge','wasm-merge.exe'):
                p=Path(root)/'bin'/exe
                if p.is_file():return str(p)
    # emsdk may not put its Binaryen directory on PATH on all hosts.
    try:
        root=subprocess.check_output(['em-config','BINARYEN_ROOT'],text=True,stderr=subprocess.DEVNULL).strip().strip('\'"')
        for exe in ('wasm-merge','wasm-merge.exe'):
            p=Path(root)/'bin'/exe
            if p.is_file():return str(p)
    except (OSError,subprocess.CalledProcessError):pass
    return None


def localize(source,dest,bits,merger=None):
    source,dest=Path(source),Path(dest)
    info=inspect(source); reporter=check_imports(info,bits)
    if reporter is None:
        shutil.copyfile(source,dest);return 'not-needed'
    if info['imports'][-1]==reporter:
        index_stable_trap(source,dest);method='index-preserving-trap'
    else:
        # If the reporter precedes the Perlin import, reindexing all Wasm
        # references is required. Delegate to Binaryen, not a partial opcode
        # parser which might corrupt exception or reference instructions.
        tool=find_merger(merger)
        require(tool is not None,'terminal reporter precedes perlin.call; install current Binaryen wasm-merge or use --wasm-merge')
        shim=dest.with_suffix('.terminal-shim.wasm');shim.write_bytes(trap_module(reporter[3]))
        merged=dest.with_suffix('.merged.wasm');merged.unlink(missing_ok=True)
        require(TERMINAL_NAME not in info['exports'],'compiler exported the reserved reporter name')
        cmd=[tool,str(source),'perlin.guest',str(shim),TERMINAL_MODULE,'--all-features','-o',str(merged)]
        print('+',' '.join(cmd),flush=True);subprocess.run(cmd,check=True)
        strip_reporter_export(merged,dest);method='binaryen-trap-link'
    final=inspect(dest)
    require(check_imports(final,bits) is None,'terminal hook is still imported after localization')
    require(final['functions']==info['functions'],'terminal localization changed guest export signatures')
    require(final['memories']==info['memories'],'terminal localization changed memory layout')
    return method
