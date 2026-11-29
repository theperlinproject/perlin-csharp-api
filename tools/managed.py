"""Generate only physical ABI glue from an upstream reference (never plugin C#).

Plugin code is compiled by the NetWasm SDK's ordinary Roslyn/CIL/AOT pipeline.
The WIT world contains only physical scalars: no canonical list/string lowering
or component wrapping occurs at Perlin's public boundary.
"""
from pathlib import Path
import re
from wasm import I32, I64, WasmError, require

# type widths below are actual Wasm signatures from the upstream probe.
# WIT uses kebab-case names; the final export section receives C ABI aliases.
def kebab(name): return name.replace('_', '-')
def pascal(name): return ''.join(x[:1].upper()+x[1:] for x in name.split('_'))

def generate(directory, mapping, signatures, bits, plugin_type):
    require(re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*',plugin_type,re.ASCII) is not None,
            'PerlinPluginType must be a fully qualified C# type name')
    p='ulong' if bits==64 else 'uint'
    wptr='u64' if bits==64 else 'u32'
    wit_types={I32:'u32',I64:'u64'}
    cs_types={I32:'uint',I64:'ulong'}
    wit=['package perlin:guest@0.1.0;', '', 'world guest {', '    import perlin: interface {',
         f'        call: func(op: u32, input: {wptr}, length: u32, output: {wptr}, capacity: u32) -> s32;',
         '    }', '    export initialize: func();']
    # Calls use C bridge pointer width, not C# ulong for all addresses.
    methods=['    public static partial void Initialize() { }']
    bodies={
        'alloc':f'return ({p})Native.Alloc(a0);', 'free':'Native.Free((nuint)a0);',
        'api_revision':'return Native.Revision();', 'api_version':'return Native.Version();',
        'subscriptions':'return Native.Subscriptions(0);', 'subscriptions_lo':'return Native.Subscriptions(0);',
        'subscriptions_hi':'return Native.Subscriptions(1);', 'subscriptions_word':'return Native.Subscriptions(a0);',
        'dispatch':'return Native.Dispatch(a0,(nuint)a1,a2);', 'dispatch_void':'_ = Native.Dispatch(a0,(nuint)a1,a2);',
        'enable':'Native.Enable();', 'enable_status':'Native.Enable(); return 0;',
        'disable':'Native.Disable();', 'disable_status':'Native.Disable(); return 0;',
    }
    for name, action in sorted(mapping.items()):
        params,results=signatures[name]
        require(all(t in wit_types for t in params+results) and len(results)<=1, f'unsupported WIT physical signature: {name}')
        args=', '.join(f'a{i}: {wit_types[t]}' for i,t in enumerate(params))
        result=' -> '+wit_types[results[0]] if results else ''
        wit.append(f'    export {kebab(name)}: func({args}){result};')
        cs_args=', '.join(f'{cs_types[t]} a{i}' for i,t in enumerate(params))
        cs_result=cs_types[results[0]] if results else 'void'
        methods.append(f'    public static partial {cs_result} {pascal(name)}({cs_args}) {{ {bodies[action]} }}')
    wit+=['}', '']
    directory=Path(directory); (directory/'wit').mkdir(parents=True,exist_ok=True)
    (directory/'wit/guest.wit').write_text('\n'.join(wit),encoding='utf-8')
    template=r'''// Generated from upstream C++ ABI probe; contains no plugin implementation.
#nullable enable
using System;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using Perlin;
namespace Perlin.Generated;

internal static partial class GuestExports
{
@METHODS@
}

internal static partial class Native
{
    private const string Lib = "perlin_native";
    [LibraryImport(Lib, EntryPoint="pc_alloc")] internal static partial nuint Alloc(uint size);
    [LibraryImport(Lib, EntryPoint="pc_free")] internal static partial void Free(nuint ptr);
    [LibraryImport(Lib, EntryPoint="pcs_revision")] internal static partial uint Revision();
    [LibraryImport(Lib, EntryPoint="pcs_version")] internal static partial uint Version();
    [LibraryImport(Lib, EntryPoint="pc_subscriptions_word")] internal static partial uint Subscriptions(uint word);
    [LibraryImport(Lib, EntryPoint="pc_dispatch")] internal static partial uint Dispatch(uint id,nuint ptr,uint len);
    [LibraryImport(Lib, EntryPoint="pc_enable")] internal static partial void Enable();
    [LibraryImport(Lib, EntryPoint="pc_disable")] internal static partial void Disable();
}

internal static unsafe class ManagedCallbacks
{
    private static PluginBase? instance;
    private static PluginBase Instance => instance ??= new global::@PLUGIN@();
    private static string Read(nuint p,uint n) => n==0 ? string.Empty : Encoding.UTF8.GetString(new ReadOnlySpan<byte>((void*)p,checked((int)n)));
    // C is not allowed to unwind a managed exception. Report plugin errors at
    // this boundary; if the host rejects logging, contain that failure too.
    private static void Report(Exception error) { try { Api.Log("C# callback failed: " + error.Message); } catch { } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_call", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static int Call(uint op,nuint input,uint len,nuint output,uint cap) =>
        PerlinImports.Call(op,(@PTR@)input,len,(@PTR@)output,cap);
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_subscriptions", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static uint Subscriptions() { try { return (uint)Instance.Subscriptions; } catch(Exception e) { Report(e); return 0; } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_enable", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Enable() { try { Instance.OnEnable(); } catch(Exception e) { Report(e); } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_disable", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Disable() { try { Instance.OnDisable(); } catch(Exception e) { Report(e); } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_tick", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Tick(float dt,ulong tick) { try { Instance.OnTick(dt,tick); } catch(Exception e) { Report(e); } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_frame", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Frame(float dt,float fps,int w,int h) { try { Instance.OnFrame(dt,fps,w,h); } catch(Exception e) { Report(e); } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_chat", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Chat(nuint sender,uint sn,nuint msg,uint mn) { try { Instance.OnChatReceived(Read(sender,sn),Read(msg,mn)); } catch(Exception e) { Report(e); } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_key", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Key(nuint id,uint n,uint down) { try { Instance.OnKey(Read(id,n),down!=0); } catch(Exception e) { Report(e); } }
    [UnmanagedCallersOnly(EntryPoint="pcs_managed_command", CallConvs=new[]{typeof(CallConvCdecl)})]
    private static void Command(nuint name,uint nn,nuint args,uint an,ulong player) { try { Instance.OnCommand(Read(name,nn),Read(args,an),player); } catch(Exception e) { Report(e); } }
}
'''
    (directory/'Guest.g.cs').write_text(template.replace('@METHODS@','\n'.join(methods)).replace('@PLUGIN@',plugin_type).replace('@PTR@',p),encoding='utf-8')
