# Perlin C# API

Real C# plugins compiled ahead of time to standalone core WebAssembly, using Roslyn (C# to CIL) and [NetWasm](https://github.com/zion-sati/NetWasm) (CIL to Wasm). The Perlin-facing wire codecs and event decoders come from the upstream [C SDK](https://github.com/theperlinproject/perlin-api), not a reimplementation in C#.

**Default: wasm64 / Memory64.** wasm32 is selectable. No C#-to-C transpiler, browser, JS adapter, WASI component or external CLR is required by the intended guest. NetWasm supplies a smaller managed runtime and GC inside the module. Its supported .NET profile is not equivalent to desktop .NET.

> The supplied GitHub Actions logs confirm successful C# and NetWasm AOT emission for both widths at upstream commit `a7f7bfb16655379d6e9a5b8a7134c60c684cb785`. The subsequent SDK packaging failed with NW1009 / NW1010. This revision takes over Perlin-specific core packaging after those precise failures. The complete new build still requires CI qualification; .NET/NetWasm and the upstream checkout are unavailable in the local test environment. See [validation](docs/validation.md).

## Write a plugin

```csharp
using Perlin;

namespace Hello;

public sealed class Plugin : PluginBase
{
    private int ticks;
    public override Events Subscriptions => Events.Tick;

    public override void OnEnable() => Api.Log("Hello from C#!");

    public override void OnTick(float deltaSeconds, ulong tick)
    {
        if (++ticks == 20)
        {
            ticks = 0;
            Api.Log("Twenty ticks!");
        }
    }
}
```

Copy `examples/Hello` as a starting project. Set `PerlinPluginType` in its `.csproj` to your fully qualified plugin type, keep a public parameterless constructor, and edit the accompanying `plugin.json`. `PluginBase` is instantiated once per guest module; use lifecycle callbacks for state and resource cleanup. This is ordinary C# with classes, methods, managed strings and arrays; compatible libraries may be referenced through MSBuild/NuGet. There is no custom parser or syntax subset. NetWasm has its own runtime/API limitations; unsupported APIs can cause a build error or fail at runtime.

## Build

Install:

- .NET SDK 10.0.303 or newer in the 10.x family (`global.json` pins the SDK family and NetWasm.Sdk 0.15.1). The compiler comes from NuGet during restore.
- Python 3.11+, Git, and an activated Emscripten SDK with `emcc`, `em++`, `emar` and working wasm64 support. Binaryen `wasm-merge` is needed if the compiler places its diagnostic hook before the Perlin host import. CI finds the Emscripten-bundled merger or downloads a checksum-verified official release.
- The upstream Perlin C SDK at the revision corresponding to the target client.

```sh
git clone https://github.com/theperlinproject/perlin-api.git .deps/perlin-api
git -C .deps/perlin-api checkout a7f7bfb16655379d6e9a5b8a7134c60c684cb785
# Activate emsdk (for example: source ~/emsdk/emsdk_env.sh)
python tools/build.py examples/Hello/Hello.csproj --name hello
python tools/build.py examples/Hello/Hello.csproj --name hello --bits 32
```

On Windows, activate the Emscripten SDK in PowerShell first and use `py -3` instead of `python` if necessary. The script accepts `--cc`, `--emxx`, `--ar`, `--dotnet`, `--api`, `--reference`, `--wasm-merge` and `--output` to select tools and paths. Windows launcher names and builds have not been verified here. `--reference` must point to a known-good, same-width core plugin from the matching SDK revision.

`tools/build.py` compiles the official C++ sample as an ABI oracle, generates a scalar WIT contract and C# ABI glue, compiles the upstream C bridge as an archive, and invokes `dotnet publish` to run Roslyn and NetWasm. Always build plugins through `tools/build.py`, not by distributing a direct `dotnet publish` artifact. The final format is a raw core module, not a WIT component.

### NetWasm 0.15.1 packaging fix

- **NW1009 (wasm32):** NetWasm's plain-core packaging rejects its own `netwasm.host.v1#report_terminal_exception_v2` import. The Perlin packager resolves that specific diagnostic function to a guest-local `unreachable` trap, using the exact function signature from the emitted module. Caught plugin exceptions still use the existing logging callback. An uncaught terminal exception traps; it never returns fake success.
- **NW1010 (wasm64):** the component encoder has no memory64 producer support. Instead of attempting to distribute a component, the packager consumes the actual core emitted by NetWasm. The helper accepts only the two known post-emission packaging diagnostics, requires a newly emitted core artifact, and rejects other compiler/linker/restore errors. A direct `dotnet publish` may still report the known packaging error with this pinned SDK; the Perlin helper is the final packager.
- **CS8669:** the generated C# file now explicitly enables nullable annotations.

For the common `[perlin.call, terminal reporter]` import order, localization preserves every original function index. If the order is reversed, Binaryen `wasm-merge` links the typed, memoryless trap shim. Name normalization and the strict Perlin ABI verifier run afterwards. Unknown imports, invalid signatures, extra Perlin exports, shared memory and wrong widths still fail. The final module must contain only the real `perlin.call` host import. No C# transpiler or fake host is used in production.

Artifacts:

```text
build/wasm64/hello/hello.wasm
build/wasm64/hello/hello.json
build/wasm64/hello/_build/abi-report.json
```

For wasm32, the output is under `build/wasm32/hello`. Only the verified `.wasm` and `.json` are intended for the mods folder; the ABI report is diagnostic. Use the matching Perlin engine and verify actual load before distributing. NetWasm uses modern WebAssembly instructions, including exception handling; an engine that lacks these features cannot load the module even if its memory width and ABI match.

## GitHub Actions

CI runs the offline bridge tests, builds the managed SDK library, and builds the example from real C# with both memory widths. The matrix checks out the upstream revision from the supplied failure log by default; set the repository variable `PERLIN_API_REF` to override it. Wasmtime mock-host execution is required before the per-width artifacts are uploaded. CI has read-only permissions and performs no pushes or deployments.

CI preserves `dotnet.log`, the AOT `raw-core.wasm`, its physical `raw-abi.json`, and the reference/final modules in `diagnostics-wasm32` / `diagnostics-wasm64` if a matrix job fails. Successful jobs upload only verified plugins, manifests, and ABI reports.

The `perlin_subscriptions_hi` error is addressed by accepting the `() -> i32` export and routing it to subscription word 1. Low/legacy exports use word 0. The reference build uses `-m32` or `-m64` instead of the deprecated `-sMEMORY64` flag. Unknown ABI changes still fail explicitly.

## Notes for migrating from the original starter

Replace the old starter files rather than merely overlaying this ZIP; delete obsolete `tools/compiler.py`, `tools/facade.py`, `bindings.json`, and `tests/test_compiler.py` if present. Preserve your repository's license and any unrelated changes. The previous static callback example is replaced by the `PluginBase` class pattern. The build still accepts a `.cs` path if it sits next to exactly one `.csproj`, but the project is the compilation unit.

See [API reference](docs/api.md), [maintainer guide](docs/maintaining.md), and [validation](docs/validation.md).

## Licensing

Retain the destination repository's MIT license. NetWasm's compiler and tools use the NetWasm Community License; its deployable runtime and libraries have separate licenses and notices. Review the [license map](https://github.com/zion-sati/NetWasm/blob/main/LICENSE-MAP.md) and preserve notices as applicable. The compiler is an external build dependency, not vendored here. See [LICENSE-NOTE.md](LICENSE-NOTE.md).
