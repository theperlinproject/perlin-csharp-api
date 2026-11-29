# Perlin C# API

An early, runtime-free C# plugin SDK for [Perlin](https://github.com/theperlinproject/perlin-api). It compiles a deliberately small subset of C# ahead of time to C and then **real core WebAssembly**. The default target is **wasm64 / memory64**; wasm32 is also available.

> **Status: maintainer starter, not a production release.** This is not a full .NET runtime or a general C# compiler. Both memory widths have been built and inspected against the included offline test double; the wasm32 guest has passed a mock-host execution test. The upstream build and in-game integration still need verification. See [validation](docs/validation.md).

## Why this approach?

Perlin's existing C SDK is the authoritative API. Its generated `sdk/perlin_abi.h` defines host operations, wire codecs and fixed-width protocol values. This project consumes `sdk/perlin.h` directly. It does not fork the protocol, create a new host import, or require a CLR, JavaScript, a component-model adapter, or a WASI filesystem inside the game.

```text
Plugin.cs  -->  Perlin AOT frontend  -->  generated C
                                             |
                             native/api.c + upstream sdk/perlin.h
                                             |
                               Clang / LLD (wasm64 or wasm32)
                                             |
                                      plugin.wasm + plugin.json
```

The regular .NET WASI ecosystem cannot be assumed to produce memory64 modules. Rather than advertise a nonexistent `wasi-wasm64` runtime identifier, this starter uses a small native compiler backend. The .NET reference assembly is only for IDE support and C# type checking. It does not ship with the guest.

## Write a plugin

```csharp
using Perlin;

public static class Plugin
{
    public static void OnEnable()
    {
        Api.Log("Hello from C#!");
        Api.RegisterCommand("hello", "/hello", "Say hello");
    }

    public static void OnCommand(string name, string args, ulong player)
    {
        if (name == "hello")
        {
            Api.Message("Hello from Perlin!");
        }
    }
}
```

Use [examples/Hello](examples/Hello) as a starting point. Open `Perlin.CSharp.sln` in Visual Studio or Rider for normal editing and completion. `dotnet build` checks the C# project; it does **not** create the WebAssembly plugin. The AOT compiler is the deployment build.

## Build

Requirements:

- Python 3.10 or later, Git, and Clang/LLD with the wasm32 and wasm64 targets.
- Emscripten SDK with standalone memory64 support, activated in your shell, for the upstream ABI reference probe. Alternatively, supply a known-good upstream-built reference `.wasm` of the same width with `--reference`.
- .NET 8 SDK is optional for IDE/reference-project validation.

From this repository's root, fetch the official C SDK:

```sh
git clone https://github.com/theperlinproject/perlin-api.git .deps/perlin-api
```

Use an upstream commit/tag matching your Perlin build. The current CI defaults to `main` while the project is being bootstrapped; pin `PERLIN_API_REF` before publishing a release.

### Linux / macOS

With Emscripten activated (`source /path/to/emsdk/emsdk_env.sh`):

```sh
python3 tools/build.py examples/Hello/Plugin.cs --name hello --clang "$(em-config LLVM_ROOT)/clang"
# Explicit wasm32 alternative
python3 tools/build.py examples/Hello/Plugin.cs --name hello --bits 32 --clang "$(em-config LLVM_ROOT)/clang"
```

### Windows (PowerShell)

Activate Emscripten using `emsdk_env.ps1` in the Emscripten SDK directory first. In the C# repository:

```powershell
$llvm = (em-config LLVM_ROOT).Trim()
py -3 tools/build.py examples/Hello/Plugin.cs --name hello --clang (Join-Path $llvm 'clang.exe') --emxx em++.bat
# Optional 32-bit guest:
py -3 tools/build.py examples/Hello/Plugin.cs --name hello --bits 32 --clang (Join-Path $llvm 'clang.exe') --emxx em++.bat
```

If an LLVM installation already provides `clang` and `wasm-ld` on PATH, omit `--clang`. If the Emscripten launcher is not called `em++.bat` on your platform, set `--emxx` to its actual path. Windows commands are supplied for the maintainer to verify; Windows was not available in the development environment.

`--reference path/to/upstream-plugin.wasm` skips the reference-probe compilation. Use only a module built against the same upstream revision and target architecture. `--api path/to/perlin-api` selects a different checkout. Run `python tools/build.py --help` for the rest of the options.

The final files are:

```text
build/wasm64/hello/hello.wasm
build/wasm64/hello/hello.json
build/wasm64/hello/_build/abi-report.json  # build diagnostics, not installed
```

For wasm32 the directory is `build/wasm32/hello`. Copy **only** the matching `.wasm` and `.json` to Perlin's mods folder. The manifest is taken from `plugin.json` beside the source or via `--manifest`. See the [upstream manifest documentation](https://github.com/theperlinproject/perlin-api/blob/main/docs/manifest.md) for permissions and settings. The example needs no additional permissions.

The build checks the memory declaration and pointer signatures, compares guest export names/signatures with an upstream reference, rejects unexpected imports, and writes a report with the source, SDK header, and reference hashes. It will stop rather than silently producing a wasm32 module for a wasm64 request.

## Initial API surface

The starter includes `Api.Log`, `Message`, `Toast`, `Clock`, `PlayerPosition`, `RegisterCommand`, `UnregisterCommand`, `RegisterKey`, and `TextEquals`. Host methods return integer `Status` values; `Clock` and `PlayerPosition` return their data through `out` parameters. There is a fixed set of optional event handlers (`OnDisable`, `OnTick`, `OnFrame`, `OnChatReceived`, `OnKey`, `OnCommand`) and required `OnEnable`.

See [language and API reference](docs/api.md) for signatures and limitations, and [maintainer guide](docs/maintaining.md) for adding C bindings and eventually expanding the compiler.

## CI

`.github/workflows/ci.yml` contains:

- Reference assembly and sample project build with .NET 8; compiler tests and generated facade drift checks.
- A wasm32/wasm64 matrix that checks out the actual `perlin-api`, compiles the upstream reference and the C# example, checks the binary ABI, and exercises it with a mock host in Wasmtime.
- Downloadable per-architecture GitHub Actions artifacts containing the example `.wasm`, manifest, and ABI report.

No deployment, release, secrets or write permission is required. Pin upstream and the SDK/toolchain versions before treating CI artifacts as releases. Actual Perlin/WasmEdge/wasm3 loading is a separate release gate.

Local tests (no external Python packages required for the frontend/fixture tests):

```sh
python tools/facade.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
```

## License

The target repository uses the MIT license. Preserve its original `LICENSE` when merging this starter into the repository. The separately checked-out `perlin-api` is governed by its own license.
