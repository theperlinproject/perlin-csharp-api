# Validation: NetWasm raw runtime integration

## What the supplied GitHub Actions logs establish

At upstream revision `a7f7bfb16655379d6e9a5b8a7134c60c684cb785`, the C++ reference, C native objects and archive all built, and Roslyn/NetWasm 0.15.1 emitted `Hello.core.wasm` for both widths. The prior package recovery reached the import validator, then stopped on `netwasm.runtime.v1.initialize`. Its physical signature is `(i32,i32,i32)->()` for wasm32 and `(i64,i32,i32)->()` for wasm64. This is evidence of a missing real managed-runtime link, not a reason to implement a fake initialize function or weaken the host-import allowlist.

## Local results for this revision

| Check | Local result |
|---|---|
| Prior NW1009/NW1010 diagnostic and fresh managed-core selection | Passed with synthetic subprocess |
| `NetWasmRawWasm=true` passed to the compiler process | Passed with synthetic subprocess |
| Runtime candidate selection, duplicate copies, wrong-width and missing runtime rejection | Passed with two-module fixtures, both widths |
| Bidirectional native/runtime and managed symbol mapping | Passed with fixtures, both widths |
| Single memory ownership and compatible external memory limits | Passed with fixtures, both widths |
| Separate memory definitions and incompatible memory limits rejected | Passed with fixtures |
| Reactor wrapper preserves start, native constructor and managed initializer | Passed in Node for wasm32 and wasm64 fixtures |
| Terminal hook localization and trap behavior | Passed in Node fixtures |
| Native C bridge, subscription ABI, wasm32 event and host-call smoke | Passed with upstream-shaped fixtures |
| Binaryen reporter-first link | Skipped locally: merger unavailable |
| Binaryen two-core runtime link and actual callback/memory/startup smoke | Skipped locally: merger/optimizer unavailable |
| Actual NetWasm runtime materialization, link and Wasmtime execution | Not verified locally |
| Perlin game integration | Not verified |

`python -m unittest discover -s tests -p 'test_*.py' -v`: **12 test methods; 10 passed, 2 skipped**. The two-module and subprocess fixtures are not compiled C# or NetWasm runtime modules. Local tooling: Python, Clang/LLD 17, Node 22. The environment cannot resolve NuGet/GitHub downloads and does not have the .NET SDK, NetWasm packages, Binaryen merger/optimizer or Wasmtime installed.

## CI qualification

The workflow requires Binaryen and Wasmtime, checks out the real pinned upstream SDK, compiles the actual C# sample with the raw-mode property, resolves the matching runtime, links and checks all physical imports, memory and public ABI, then executes the resulting module. The previous packaging-recovery branch remains guarded by exact diagnostic matching and actual runtime availability. CI uploads a plugin only after all those checks succeed. A failed matrix preserves raw artifact binaries, runtime layout/interop JSON, candidate signatures, linker plans and logs. The pinned SDK's exact runtime exports and materialization path are not verified locally; the next actual CI run must establish that the integration works, including runtime startup and any additional host capabilities required by reachable managed code. No new green CI result is claimed.

## Sources

- Perlin C SDK: https://github.com/theperlinproject/perlin-api
- NetWasm target widths, raw output and application-specific runtime layout: https://github.com/zion-sati/NetWasm/blob/main/docs/targets-and-outputs.md
- NetWasm configuration and `NetWasmRawWasm`: https://github.com/zion-sati/NetWasm/blob/main/docs/configuration.md
- SDK raw-output item contract: https://socket.dev/nuget/package/netwasm.sdk
- Pinned compiler: https://www.nuget.org/packages/NetWasm.Sdk/0.15.1
- Binaryen module merging and unused-module-element removal: https://github.com/WebAssembly/binaryen
