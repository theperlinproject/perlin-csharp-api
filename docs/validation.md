# Validation: core packaging revision

## What the reported CI logs establish

At upstream revision `a7f7bfb16655379d6e9a5b8a7134c60c684cb785`, both native bridges compiled and the genuine NetWasm 0.15.1 AOT stage wrote `Hello.core.wasm`. The wasm32 SDK then failed with NW1009 for `netwasm.host.v1#report_terminal_exception_v2`; wasm64 failed with NW1010 for the unavailable memory64 component encoder. These were post-AOT packaging failures, not failures to compile C# or emit memory64.

## New local regressions

| Check | Local result |
|---|---|
| NW1009 and NW1010 exact diagnostic recognition, fresh core selection | Passed |
| Subprocess packager recovery for both targets (synthetic compiler process) | Passed |
| Unrelated errors, missing output, stale output, unexpected exit status | Rejected |
| Index-preserving diagnostic localization, both memory widths | Passed |
| Minimal patched wasm32 and memory64 runtime: Perlin host call and terminal trap | Passed in Node 22 (memory64 enabled for the tiny module) |
| Native bridge + terminal diagnostic localization, both widths | Passed, fixture |
| Full wasm32 bridge lifecycle, tick, key, chat, command, allocation | Passed, fixture in Node |
| Split high/low subscription ABI and wrong-width rejection | Passed, fixture |
| Unknown import rejected | Passed |
| Reporter-first Binaryen merger path | Not run locally (wasm-merge unavailable); required in CI |
| Real C# compilation and final plugin execution after this revision | Not run locally |
| Full memory64 bridge runtime / actual Perlin client | Not run locally |

`python -m unittest discover -s tests -p 'test_*.py' -v`: 8 test methods, 7 passed and 1 skipped locally. Tests include subcases for both widths. The synthetic compiler process does not compile C#; it reproduces the observed packaging boundary. The other local binaries are explicitly C fixtures, not production plugins. Local tools: Clang/LLD 17 and Node 22; no .NET SDK, NetWasm, Binaryen merger, Wasmtime or live upstream checkout was available.

CI now runs the regression suite with current Binaryen and Wasmtime, builds real C# against the pinned upstream SDK, and runs the actual compiled guest through the mock Perlin host on both widths. The ABI verifier must still pass before the smoke test or release artifact. Failure artifacts retain original compiler output and binary signatures. No successful CI run for this new revision or real in-game load is claimed.

## References

- Upstream C SDK: https://github.com/theperlinproject/perlin-api
- NetWasm target widths and output formats: https://github.com/zion-sati/NetWasm/blob/main/docs/targets-and-outputs.md
- NetWasm project kinds and configuration: https://github.com/zion-sati/NetWasm/blob/main/docs/project-kinds.md
- NetWasm diagnostics: https://github.com/zion-sati/NetWasm/blob/main/docs/diagnostics.md
- Pinned compiler: https://www.nuget.org/packages/NetWasm.Sdk/0.15.1
- Binaryen wasm-merge: https://github.com/WebAssembly/binaryen#wasm-merge
- Binaryen CI fallback release: https://github.com/WebAssembly/binaryen/releases/tag/version_133
