# Maintaining Perlin C# bindings

## Architecture

1. `tools/build.py` builds a reference module from `PERLIN_REGISTER` in the official upstream C++ SDK. The reference is used only as an ABI oracle.
2. `tools/wasm.py` checks the binary signatures, memory width and exports; `tools/managed.py` emits scalar WIT and C# boundary methods. It never parses or translates plugin logic.
3. `native/` includes the official C SDK and supplies native functions used through `LibraryImport`. Native callbacks use named `UnmanagedCallersOnly` entries. `host.c` routes the SDK's host-call linker symbol through a managed WIT import to the sole physical `perlin.call` host function.
4. Roslyn and NetWasm 0.15.1 compile the reachable managed program. `NetWasmRawWasm=true` requests raw artifacts, not a component. `core_output.py` selects the newly emitted managed core. An application-specific runtime is materialized by the SDK using its layout sidecar; never use a generic runtime from the NuGet cache. The precise old packaging diagnostic recovery is retained only if actual required runtime output is available.
5. `runtime_link.py` checks the real runtime import signatures, finds a matching runtime from the current invocation, plans named bidirectional dependencies and memory ownership, and invokes Binaryen `wasm-merge`. It preserves actual runtime initialization and native constructors and hides internal exports. A typed local trap replaces only the terminal diagnostic hook. `wasm-opt --remove-unused-module-elements` prunes unreachable internals. Unknown reachable host calls are not stubbed.
6. `normalize.py` renames the compatible ABI names. `verify` enforces the required Perlin exports, exactly one nonshared memory, reactor entry and only `perlin.call`. The actual Wasmtime smoke test remains a separate required CI gate.

## Upstream changes

The reported revision exposes `perlin_subscriptions_hi: () -> i32`. Low/legacy subscription functions return word 0; high returns word 1; indexed subscription exports return their requested word. Update the native mask logic as new events are bound, not by ignoring extra exports. New unknown signatures are deliberate build failures. Use the pinned upstream revision in CI, then explicitly qualify any later revision.

## Add a binding

Use the generated `Perlin*Request`/response types and operations in `native/api.c`, with a bounded arena. Flatten any native struct to simple scalar/pointer-length parameters in `native/interop.c`, and declare the matching `LibraryImport` in `src/Perlin.Api/Api.cs`. Never assume managed object layouts match C. Copy strings and return values to managed storage. Add callback support in `native/events.c`, `PluginBase`, and `tools/managed.py` for new events. Add mock-host tests for request and response bytes and negative statuses.

## Toolchain and deployment

NetWasm is pre-1.0 and uses a separate runtime from desktop .NET. Pin versions and verify the runtime/feature set against actual Perlin engines. In particular, actual raw core output is available for both widths; component packaging is wasm32-only. Modern exception handling, table/memory64, SIMD and other Wasm features must be accepted by the engine. A green ABI check alone does not establish loadability. The real Wasmtime mock-host test and actual Perlin integration are separate required gates. Keep NetWasm and upstream notices with redistributions as applicable.

## Debugging compiler output

`_build/dotnet.log` keeps original compiler messages. `raw-core.wasm`, `raw-abi.json`, `raw-runtime.wasm`, `runtime-abi.json`, `runtime-candidates.json` and `runtime-link-plan.json` show the real modules and planned links. `netwasm-inputs.txt` captures SDK items and `fresh-local-wasm.txt` tracks rewritten project-local artifacts. `abi-report.json` records final signatures, runtime and plugin hashes, and packaging/terminal policy. If a job fails, download the `diagnostics-wasm32` or `diagnostics-wasm64` artifact, not just the console excerpt. Do not remove or fake required runtime imports to make validation pass. CI must validate actual output before distribution; local fixture results alone do not qualify NetWasm output.
