"""Link the application's actual NetWasm runtime, never stub runtime calls.

NetWasm's raw output is a managed module plus an application-specific native
runtime module. Binaryen performs the actual relocation of function, table,
exception, global and memory indices. Our transformations only change module
and export names, and construct an explicit reactor initializer if needed.
"""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

from wasm import I32, I64, Reader, WasmError, inspect, require
from normalize import aliases, leb, name, section
from terminal import (TERMINAL_MODULE, TERMINAL_NAME, find_merger, host_import,
                      localize, trap_module)

RUNTIME = 'netwasm.runtime.v1'
APP = 'perlin.managed'
CORE_RUNTIME = 'perlin.runtime'
MEMORY_OWNER = 'perlin.shared-memory'
CORE_HEADER = b'\0asm\x01\0\0\0'
PRIVATE = '__perlin_runtime_link_'


def runtime_imports(info):
    return [entry for entry in info['imports'] if entry[0] == RUNTIME]


def provider_export(info, entry):
    """Find a matching named export, with scalar signature checks.

    The versioned runtime contract uses flat names. Also recognize the exact
    conventional runtime symbol prefixes, never match arbitrary signatures.
    Binaryen additionally checks the non-function resource types at link time.
    """
    mod, fn, kind, sig = entry
    names = [fn]
    if mod == RUNTIME:
        names += ['netwasm_runtime_'+fn, '__netwasm_runtime_'+fn]
    for n in names:
        if n in info['exports'] and info['exports'][n][0] == kind:
            if kind == 0 and info['functions'].get(n) != sig:
                continue
            return n
    return None


def locate_runtime(raw, work, bits):
    """Discover only current invocation's application-specific runtime.

    Do not take a fixed runtime from a NuGet package: its data/stack/heap
    addresses must have been calculated for this particular managed module.
    """
    raw, work = Path(raw).resolve(), Path(work).resolve()
    managed = inspect(raw)
    required = runtime_imports(managed)
    if not required:
        return None
    ptr = I64 if bits == 64 else I32
    for entry in required:
        if entry[1] == 'initialize':
            require(entry[2:] == (0, ((ptr,I32,I32),())),
                    f'unsupported NetWasm runtime initialize signature: {entry[3]}')
    roots = [work/'dotnet-artifacts', work/'publish']
    # Include the named SDK item outputs when they are inside this isolated
    # invocation's tree. All inputs remain inspectable in failure artifacts.
    paths = set()
    for root in roots:
        if root.exists(): paths.update(p.resolve() for p in root.rglob('*.wasm'))
    fresh_list=work/'fresh-local-wasm.txt'
    if fresh_list.is_file():
        paths.update(Path(line.strip()).resolve() for line in fresh_list.read_text(encoding='utf-8').splitlines() if line.strip())
    capture = work/'netwasm-inputs.txt'
    if capture.is_file():
        for line in capture.read_text(encoding='utf-8-sig').splitlines():
            p=Path(line.strip()).resolve()
            if p.is_relative_to(work) and p.is_file() and p.suffix=='.wasm': paths.add(p)
    paths.discard(raw)
    candidates = {}
    inventory = []
    for p in sorted(paths):
        if not p.is_file(): continue
        data=p.read_bytes()
        if not data.startswith(CORE_HEADER): continue
        try: info=inspect(p)
        except (ValueError, IndexError) as exc:
            inventory.append({'file':str(p),'parse_error':str(exc)});continue
        # A raw host may provide the one shared memory independently. Its
        # physical owner is resolved separately; runtime functions are never
        # inferred from the memory alone.
        missing=[e[1] for e in required if e[2]!=2 and provider_export(info,e) is None]
        wrong_width=any(m['bits']!=bits for m in info['memories'])
        inventory.append({'file':str(p),'missing_runtime_symbols':missing,
                          'wrong_width':wrong_width,'abi':info})
        if not missing and not wrong_width:
            candidates.setdefault(hashlib.sha256(data).hexdigest(),p)
    (work/'runtime-candidates.json').write_text(json.dumps(inventory,indent=2)+'\n',encoding='utf-8')
    require(len(candidates)==1,
            f'expected one application-specific NetWasm runtime providing {[e[1] for e in required]}, found {len(candidates)}; '
            'inspect netwasm-inputs.txt, runtime-candidates.json and dotnet.log (NetWasmRawWasm=true required)')
    return next(iter(candidates.values()))


def rewrite_names(src, dst, imports=None, exports=None, retain=None):
    """Rewrite only section names. Retain original descriptor bytes/indices."""
    imports, exports = imports or {}, exports or {}
    r=Reader(Path(src).read_bytes());out=bytearray(r.take(8))
    require(bytes(out)==CORE_HEADER,'expected core module')
    while not r.done():
        sid=r.byte();payload=bytes(r.take(r.uleb()))
        if sid==2:
            s=Reader(payload);count=s.uleb();b=bytearray(leb(count))
            for _ in range(count):
                mod,fn=s.name(),s.name();start=s.i;kind=s.byte()
                if kind==0:s.uleb()
                elif kind==1:s.table()
                elif kind==2:s.limits()
                elif kind==3:s.take(2)
                elif kind==4:s.uleb();s.uleb()
                else:raise WasmError(f'unknown import kind {kind}')
                m,n=imports.get((mod,fn),(mod,fn))
                b.extend(name(m)+name(n)+bytes(s.data[start:s.i]))
            require(s.done(),'malformed import section');payload=bytes(b)
        elif sid==7:
            s=Reader(payload);items=[];seen=set()
            for _ in range(s.uleb()):
                n=s.name();kind=s.byte();idx=s.uleb()
                if retain is not None and n not in retain:continue
                n=exports.get(n,n)
                require(n not in seen,f'duplicate linked export {n}');seen.add(n)
                items.append(name(n)+bytes([kind])+leb(idx))
            require(s.done(),'malformed export section');payload=leb(len(items))+b''.join(items)
        out.extend(section(sid,payload))
    Path(dst).write_bytes(out)


def link_plan(managed, runtime, bits):
    """Resolve the private two-module graph. Unknown host imports stay explicit."""
    require(not any(n.startswith(PRIVATE) for n in managed['exports']), 'reserved managed export prefix')
    # Rename runtime exports even if currently non-conflicting. That keeps the
    # runtime ABI private and makes the selected managed initializer unambiguous.
    rexports={n:PRIVATE+str(i) for i,n in enumerate(runtime['exports'])}
    gm,rm={},{}
    reporter=None
    unresolved=[]
    for consumer,peer,changes,provider,renames in (
            (managed,runtime,gm,CORE_RUNTIME,rexports),
            (runtime,managed,rm,APP,{})):
        for entry in consumer['imports']:
            mod,fn,kind,sig=entry
            if host_import(entry,bits):
                changes[(mod,fn)]=('perlin','call');continue
            if (mod,fn)==(TERMINAL_MODULE,TERMINAL_NAME):
                require(kind==0 and sig is not None and all(t in (I32,I64,0x7c,0x7d) for t in sig[0]+sig[1]),
                        f'unsupported terminal diagnostic type {sig}')
                require(reporter is None or reporter==sig,'inconsistent terminal diagnostic types')
                reporter=sig;continue
            # netwasm.host.v1 is a host capability namespace, never treat it
            # as a private dependency merely because a name happens to match.
            if (mod.startswith('netwasm.') and mod!=TERMINAL_MODULE) or mod=='env':
                target=provider_export(peer,entry)
                if target is not None:
                    changes[(mod,fn)]=(provider,renames.get(target,target));continue
            unresolved.append(entry)
    for entry in runtime_imports(managed):
        if entry[2]!=2:
            require(entry[:2] in gm,f'runtime does not implement {entry[0]}.{entry[1]}: {entry[3]}')
    return gm,rm,rexports,reporter,unresolved


def shared_memory_plan(guest,runtime,bits,gm,rm,re):
    """Connect the real single memory; synthesize only a missing resource.

    Some raw hosts supply linear memory to both cores. That is not a runtime
    function stub: allocate a core memory whose type satisfies both physical
    import constraints. If one core owns the memory, use that exact definition.
    Never combine two independent address spaces or change data/heap offsets.
    """
    infos=[guest,runtime];maps=[gm,rm]
    mem_imports=[[e for e in i['imports'] if e[2]==2] for i in infos]
    defined=[];limits=[]
    for i,imports in zip(infos,mem_imports):
        require(len(i['memories'])<=1 and len(imports)<=1,'multiple memory resources in a raw NetWasm core')
        defined.append(len(i['memories'])-len(imports))
        for m in i['memories']:
            require(m['bits']==bits and not m['shared'],'raw runtime memory width or sharing mismatch')
            limits.append(m)
        for mod,fn,_,_ in imports:
            require((mod=='env' or mod.startswith('netwasm.')) and fn in ('memory','linear_memory','__linear_memory'),
                    f'unsupported external memory binding {mod}.{fn}')
    require(sum(defined)<=1,'managed and native runtime define different memories; cannot share pointers safely')
    if sum(defined)==1:
        owner=defined.index(1);provider=APP if owner==0 else CORE_RUNTIME
        if mem_imports[1-owner]:
            names=[n for n,(kind,idx) in infos[owner]['exports'].items() if kind==2 and idx==0]
            require(bool(names),'memory owner does not export its linear memory')
            export='memory' if 'memory' in names else names[0]
            if owner==1:export=re[export]
            maps[1-owner][mem_imports[1-owner][0][:2]]=(provider,export)
        return None
    require(bool(limits),'no linear memory in the managed/runtime pair')
    minimum=max(m['minimum'] for m in limits)
    maxima=[m['maximum'] for m in limits if m['maximum'] is not None]
    maximum=min(maxima) if maxima else None
    require(maximum is None or maximum>=minimum,'incompatible shared memory limits')
    flags=(4 if bits==64 else 0)|(1 if maximum is not None else 0)
    lim=leb(flags)+leb(minimum)+(leb(maximum) if maximum is not None else b'')
    export=PRIVATE+'memory'
    for imports,changes in zip(mem_imports,maps):
        if imports:changes[imports[0][:2]]=(MEMORY_OWNER,export)
    return CORE_HEADER+section(5,leb(1)+lim)+section(7,leb(1)+name(export)+b'\x02\x00')

def find_optimizer(merger):
    p=Path(merger)
    if not p.is_absolute():
        p=Path(shutil.which(str(p)) or p)
    exe=p.with_name('wasm-opt.exe' if p.suffix=='.exe' else 'wasm-opt')
    return str(exe) if exe.is_file() else shutil.which('wasm-opt')


def prepare_reactor(src,dst,guest_init,runtime_init=None):
    """Keep start/ctor execution in the explicit Perlin reactor initializer.

    The merged start is not silently discarded. Append a wrapper (no existing
    index shifts) which calls it, any separate native reactor initializer,
    then the managed initializer. Only a () -> () entry is accepted.
    """
    info=inspect(src)
    require(info['functions'].get(guest_init)==((),()),'managed initializer must be () -> ()')
    calls=[]
    r=Reader(Path(src).read_bytes());header=bytes(r.take(8));sections=[]
    imported_count=sum(e[2]==0 for e in info['imports']);functions=None
    while not r.done():
        sid=r.byte();payload=bytes(r.take(r.uleb()))
        if sid==8:
            s=Reader(payload);calls.append(s.uleb());require(s.done(),'malformed start section');continue
        sections.append((sid,payload))
    for n in (runtime_init,guest_init):
        if n is None:continue
        require(info['functions'].get(n)==((),()),f'invalid initializer signature: {n}')
        index=info['exports'][n][1]
        if index not in calls:calls.append(index)
    if len(calls)==1 and calls[0]==info['exports'][guest_init][1] and not info['start']:
        shutil.copyfile(src,dst);return guest_init
    # Find the existing void function type from the managed initializer's
    # declaration. The initializer must be a defined function, not host code.
    idx=info['exports'][guest_init][1]
    for sid,payload in sections:
        if sid==3:
            s=Reader(payload);functions=s.vec(s.uleb);require(s.done(),'malformed function section')
    require(functions is not None and imported_count<=idx<imported_count+len(functions),'initializer is not a defined function')
    type_idx=functions[idx-imported_count]
    wrapper_idx=imported_count+len(functions)
    wrapper=PRIVATE+'reactor'
    require(wrapper not in info['exports'],'reactor export already exists')
    body=b'\x00'+b''.join(b'\x10'+leb(i) for i in calls)+b'\x0b'
    out=bytearray(header)
    for sid,payload in sections:
        if sid in (3,7,10):
            s=Reader(payload);count=s.uleb();tail=bytes(s.data[s.i:])
            addition={3:leb(type_idx),7:name(wrapper)+b'\x00'+leb(wrapper_idx),10:leb(len(body))+body}[sid]
            payload=leb(count+1)+tail+addition
        out.extend(section(sid,payload))
    Path(dst).write_bytes(out)
    return wrapper


def link_runtime(raw,runtime,dest,bits,mapping,reference,merger=None):
    """Return the link policy; final Perlin verification is still mandatory."""
    raw,dest=Path(raw),Path(dest)
    if runtime is None:
        return {'runtime_link':'already-contained','terminal_exception_policy':localize(raw,dest,bits,merger)}
    runtime=Path(runtime)
    gi,ri=inspect(raw),inspect(runtime)
    gm,rm,re,reporter,unresolved=link_plan(gi,ri,bits)
    memory_owner=shared_memory_plan(gi,ri,bits,gm,rm,re)
    work=dest.parent
    plan={'managed_imports':[[*k,*v] for k,v in gm.items()],
          'runtime_imports':[[*k,*v] for k,v in rm.items()],
          'unresolved_before_dead_code_elimination':[e for e in unresolved if e[:2] not in gm and e[:2] not in rm],
          'runtime_exports':re,'external_memory_materialized':memory_owner is not None}
    (work/'runtime-link-plan.json').write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
    (work/'runtime-abi.json').write_text(json.dumps(ri,indent=2)+'\n',encoding='utf-8')
    shutil.copyfile(runtime,work/'raw-runtime.wasm')
    tool=find_merger(merger)
    require(tool is not None,'NetWasm runtime linking requires Binaryen wasm-merge')
    opt=find_optimizer(tool)
    require(opt is not None,'NetWasm runtime linking requires Binaryen wasm-opt beside wasm-merge or on PATH')
    guest_input=work/'managed-link-input.wasm';runtime_input=work/'runtime-link-input.wasm'
    rewrite_names(raw,guest_input,imports=gm)
    rewrite_names(runtime,runtime_input,imports=rm,exports=re)
    args=[tool,str(runtime_input),CORE_RUNTIME,str(guest_input),APP]
    if memory_owner is not None:
        memory=work/'shared-memory.wasm';memory.write_bytes(memory_owner)
        args += [str(memory),MEMORY_OWNER]
    if reporter is not None:
        shim=work/'terminal-shim.wasm';shim.write_bytes(trap_module(reporter))
        args += [str(shim),TERMINAL_MODULE]
    merged=work/'runtime-merged.wasm';merged.unlink(missing_ok=True)
    args+=['--all-features','-o',str(merged)]
    print('+',' '.join(args),flush=True);subprocess.run(args,check=True)
    mi=inspect(merged)
    # wasm-merge can retain dead, already fused imports until DCE. Check
    # the exact memory count after pruning; every intermediate memory type
    # must still match the selected width.
    require(bool(mi['memories']) and all(m['bits']==bits and not m['shared'] for m in mi['memories']),
            'runtime link changed memory width or sharing')
    require(not runtime_imports(mi),'runtime calls remain imported after linking')
    require('_start' not in gi['exports'],'managed output is a command, not a reactor')
    if gi['functions'].get('_initialize')==((),()): init='_initialize'
    else:
        options=[n for n in gi['functions'] if n in aliases('initialize',bits) and gi['functions'][n]==((),())]
        require(len(options)==1,f'cannot identify managed initializer: {options}');init=options[0]
    runtime_init=re.get('_initialize')
    # The real runtime.initialize(ptr, i32, i32) is called by managed code;
    # it is NOT the native reactor _initialize and must never be faked.
    ready=work/'runtime-reactor.wasm';wrapper=prepare_reactor(merged,ready,init,runtime_init)
    mi=inspect(ready)
    retained={wrapper}
    ref=inspect(reference)
    for n in mapping:
        options=[k for k in gi['functions'] if k in aliases(n,bits) and gi['functions'][k]==ref['functions'][n]]
        require(len(options)==1,f'cannot identify managed ABI export {n}: {options}')
        retained.add(options[0])
    memory_exports=[n for n,(k,idx) in mi['exports'].items() if k==2]
    require(bool(memory_exports),'linked runtime has no exported memory')
    mem=('memory' if 'memory' in memory_exports else re.get('memory') if re.get('memory') in memory_exports
         else PRIVATE+'memory' if PRIVATE+'memory' in memory_exports else memory_exports[0])
    retained.add(mem)
    stripped=work/'runtime-private-stripped.wasm'
    rewrite_names(ready,stripped,exports={wrapper:'_initialize',mem:'memory'},retain=retained)
    # Drop unused support functions/imports after their private exports have
    # been hidden. No unknown reachable host import will be accepted below.
    args=[opt,str(stripped),'--all-features','--remove-unused-module-elements','-o',str(dest)]
    print('+',' '.join(args),flush=True);subprocess.run(args,check=True)
    final=inspect(dest)
    require(not final['start'],'linked reactor still has a start section')
    require(len(final['memories'])==1 and final['memories'][0]['bits']==bits and not final['memories'][0]['shared'],
            'linked reactor must have one correctly sized nonshared memory')
    require(len(final['imports'])==1 and host_import(final['imports'][0],bits),
            'unresolved reachable host imports after runtime linking: '+str(final['imports']))
    return {'runtime_link':'application-specific-binaryen-merge',
            'runtime_sha256':hashlib.sha256(runtime.read_bytes()).hexdigest(),
            'external_memory_materialized':memory_owner is not None,
            'terminal_exception_policy':'binaryen-trap-link' if reporter is not None else 'not-needed'}
