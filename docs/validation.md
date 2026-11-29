# Validation

| Check | Local result |
|---|---|
| New low/high subscription ABI (including split-only reference) | Passed, both widths, fixture |
| Generated managed ABI routes high word to index 1 | Passed, both widths |
| Native bridge with test callbacks and actual memory32/memory64 | Passed, both widths |
| Wrong memory width rejected | Passed, both widths |
| Name-only ABI normalization on fixture | Passed, both widths |
| Event 40 returns upper word bit 8 | Passed in wasm32 Node runtime |
| Lifecycle, tick, key, chat, command and allocation mock tests | Passed in wasm32 Node runtime, C callback stand-in |
| Real Roslyn + NetWasm build | Not run locally |
| Memory64 runtime smoke | Not run locally |
| Upstream SDK checkout at reported revision | Not run locally |
| Actual Perlin client loading | Not run |

`python -m unittest discover -s tests -p 'test_*.py' -v` passed locally using Clang/LLD 17 and Node 22. The C-only fixture is intentionally not a compiled C# plugin. No production WASM binaries are included. The local environment had no .NET SDK, Wasmtime, live upstream checkout, or Perlin. CI installs .NET 10, resolves the pinned NetWasm compiler from NuGet, builds both widths against the real C SDK, verifies the physical ABI, and executes both guests in Wasmtime. No CI results are claimed yet.

The exact reported error `unsupported upstream export perlin_subscriptions_hi: ((), (127,))` is covered by the new ABI fixture. `127`/`0x7f` is the Wasm i32 value type. Emscripten's `MEMORY64` deprecation is unrelated and the reference probe now uses the standard `-m32` / `-m64` driver flags.

## References

- Upstream C SDK: https://github.com/theperlinproject/perlin-api
- NetWasm output types and target widths: https://github.com/zion-sati/NetWasm/blob/main/docs/project-kinds.md
- Runtime requirements and memory widths: https://github.com/zion-sati/NetWasm/blob/main/docs/targets-and-outputs.md
- Native interop: https://github.com/zion-sati/NetWasm/blob/main/docs/static-native-interop.md
- WIT bindings: https://github.com/zion-sati/NetWasm/blob/main/docs/wit-bindings.md
- Pinned package: https://www.nuget.org/packages/NetWasm.Sdk/0.15.1
