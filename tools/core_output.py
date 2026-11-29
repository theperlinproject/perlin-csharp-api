"""Request NetWasm raw output and identify the fresh managed core artifact.

NetWasm 0.15.1 can emit the managed core successfully and then reject the
packaging operation (NW1009 for its terminal diagnostic import, or NW1010
for the unsupported memory64 component encoder). Only those two exact
post-emission diagnostics are recoverable. The final module still goes
through runtime linking, physical ABI verification and CI execution.
"""
import re
import shutil
import subprocess
from pathlib import Path

from wasm import WasmError, require

TERMINAL_IMPORT = 'netwasm.host.v1#report_terminal_exception_v2'


def packaging_diagnostic(line, bits):
    """Recognize only the two reported 0.15.1 packaging errors."""
    if 'error' not in line.lower():
        return None
    if ('NW1009:' in line and "a plain core module imports only its world's functions" in line
            and f"imports '{TERMINAL_IMPORT}'" in line):
        return 'NW1009'
    if (bits == 64 and 'NW1010:' in line
            and 'wasm64 component packaging is unavailable' in line
            and 'emit a wasm64 core module' in line):
        return 'NW1010'
    return None


def select_emitted_core(log, returncode, bits, artifacts, published, cwd, fresh_paths=()):
    """Accept only a freshly emitted file in the isolated invocation dirs."""
    artifacts, published, cwd = (Path(p).resolve() for p in (artifacts, published, cwd))
    # A nonzero result must be attributable exclusively to the precise
    # packaging diagnostics, not a Roslyn, restore, AOT or linker error.
    recovered = []
    fresh_paths = {Path(p).resolve() for p in fresh_paths}
    if returncode:
        require(returncode == 1, f"unexpected compiler process exit {returncode}")
        require("Unhandled exception" not in log, "unexpected unhandled compiler exception")
        # MSBuild can repeat errors in its summary; preserve all in the log.
        error_lines = [line for line in log.splitlines()
                       if re.search(r'\berror\s*(?:\([^)]*\)\s*)?(?::|[A-Z]+\d+\s*:)', line, re.I)]
        require(bool(error_lines), 'dotnet failed without a recognized packaging diagnostic')
        for line in error_lines:
            code = packaging_diagnostic(line, bits)
            require(code is not None, 'dotnet failed before or outside the recoverable packaging boundary: '+line)
            recovered.append(code)
        require('Managed compilation completed.' in log, 'NetWasm did not complete AOT emission')
    # Use the compiler's own path, not a stale module from another target or
    # an arbitrary file published by the SDK. The artifact tree is recreated
    # for each invocation, including repeated wasm32/wasm64 builds.
    emitted = []
    for line in log.splitlines():
        m = re.search(r'NetWasm:\s*Wrote\s+(.+?\.core\.wasm)\.?\s*$', line)
        if not m:
            continue
        p = Path(m.group(1).strip('"\''))
        p = (cwd/p).resolve() if not p.is_absolute() else p.resolve()
        if p.is_relative_to(artifacts) or p.is_relative_to(published) or p in fresh_paths:
            if p.is_file() and p not in emitted:
                emitted.append(p)
    # On a successful build, use the actual emitted core rather than a
    # component. If the SDK does not print its path, discover within the
    # isolated output tree only.
    if not emitted and not returncode:
        emitted = sorted(set(artifacts.rglob('*.core.wasm')) | set(published.rglob('*.core.wasm')))
    require(len(emitted) == 1,
            f'expected one fresh AOT core module, found {len(emitted)}; inspect dotnet.log (artifact isolation is required)')
    return emitted[0], sorted(set(recovered))


def publish_core(dotnet, project, work, bits, cwd):
    work = Path(work).resolve()
    artifacts = work/'dotnet-artifacts'; published = work/'publish'
    for path in (artifacts, published):
        shutil.rmtree(path, ignore_errors=True)
        path.mkdir(parents=True)
    # Some SDK versions derive their intermediate path from the project bin
    # rather than ArtifactsPath. Permit only a file that was demonstrably
    # rewritten during this invocation and explicitly named in the AOT log.
    project = Path(project).resolve()
    def stamp(p):
        st = p.stat()
        return (st.st_mtime_ns, st.st_ctime_ns, st.st_size)
    def local_outputs():
        return {p.resolve(): stamp(p) for d in ('bin','obj')
                for p in (project.parent/d).rglob('*.wasm') if p.is_file()}
    (work/'netwasm-inputs.txt').unlink(missing_ok=True)
    before = local_outputs()
    command = [str(dotnet), 'publish', str(project), '-c', 'Release',
               '--artifacts-path', str(artifacts),
               f'-p:NetWasmTarget=wasm{bits}', f'-p:PerlinGeneratedDir={work}',
               '-p:NetWasmRawWasm=true',
               '-p:NetWasmMissingApiAsError=true', '-p:NetWasmCompiledUnits=false']
    print('+', ' '.join(command), flush=True)
    lines = []
    with (work/'dotnet.log').open('w', encoding='utf-8') as output:
        with subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True,
                              encoding='utf-8', errors='replace') as proc:
            for line in proc.stdout:
                output.write(line); lines.append(line)
                if packaging_diagnostic(line,bits):
                    print('NetWasm packaging diagnostic: NW10'+line.split('NW10',1)[-1].strip(), flush=True)
                else:
                    print(line, end='', flush=True)
            status = proc.wait()
    fresh = {p for p,st in local_outputs().items() if before.get(p) != st}
    (work/'fresh-local-wasm.txt').write_text(''.join(str(p)+'\n' for p in sorted(fresh)),encoding='utf-8')
    raw, recovered = select_emitted_core(''.join(lines), status, bits, artifacts, published, cwd, fresh)
    if recovered:
        print('NetWasm AOT emitted core; taking over final Perlin packaging after '+', '.join(recovered), flush=True)
    return raw, recovered
