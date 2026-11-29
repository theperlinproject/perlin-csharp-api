# Validation and known limitations

## Local verification for this delivery

The available sandbox had Python, Clang 17 / LLD 17 and Node.js 22, but no .NET SDK, Emscripten SDK, Wasmtime Python package or Perlin executable. GitHub repository/header pages could be inspected through the browser, but the sandbox could not resolve GitHub for a git clone or raw download. Thus the local build used the independent test-only C header subset under `tests/fixture` and a fixture ABI reference. It is not the official SDK and is explicitly rejected by the production build unless the internal test flag is provided.

| Check | Result |
|---|---|
| C# facade generation and drift check | Passed |
| Frontend unit tests (valid and invalid source) | Passed |
| Clang/LLD wasm32 compile using test fixture | Passed |
| Clang/LLD wasm64 compile using test fixture | Passed |
| Core module memory64 and i64 pointer signatures inspected | Passed |
| wasm32 guest executed with mock host in Node.js | Passed |
| wasm64 guest execution in a memory64-capable engine | Not run locally; CI configured |
| Build using actual upstream checkout/reference | Not run locally; CI configured |
| .NET reference/example project build | Not run locally; CI configured |
| In-game Perlin load and platform compatibility | Not tested; maintainer release gate |

The memory64 fixture build has an i64-pointer import and a memory64 declaration, not a renamed wasm32 file. The installed Node version rejected the wasm64 table limits in a minimal Clang-generated module even when its experimental memory64 flag was enabled, so this delivery does not claim local wasm64 runtime execution. The workflow uses a current Wasmtime with memory64 enabled for both architectures. It has not been executed from this environment.

## Source references

- Official project: https://github.com/theperlinproject/perlin-api
- C SDK: https://github.com/theperlinproject/perlin-api/blob/main/sdk/perlin.h and https://github.com/theperlinproject/perlin-api/blob/main/sdk/perlin_abi.h
- Upstream getting started and memory64 build defaults: https://github.com/theperlinproject/perlin-api/blob/main/docs/getting-started.md
- Manifest and host sandbox: https://github.com/theperlinproject/perlin-api/blob/main/docs/manifest.md
- .NET WASM build status: https://github.com/dotnet/runtime/issues/132798 and https://devblogs.microsoft.com/dotnet/extending-web-assembly-to-the-cloud/

## Why not declare full compatibility?

The local checks validate the compiler, test double, memory width, ABI shape and a smoke-test flow. They cannot establish the full actual host ABI or feature support. The first GitHub Actions run and an in-game test should be treated as integration gates. The limited language subset is intentional; ordinary .NET libraries or advanced C# constructs are not currently supported. Do not publish the mock fixtures as actual plugins or include test headers in a production SDK.
