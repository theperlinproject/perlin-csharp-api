# Maintaining Perlin C# bindings

## Architecture

1. `tools/build.py` builds a reference module from `PERLIN_REGISTER` in the official upstream C++ SDK. The reference is used only as an ABI oracle.
2. `tools/wasm.py` checks the binary signatures, memory width and exports; `tools/managed.py` emits scalar WIT and C# boundary methods. It never parses or translates plugin logic.
3. `native/` includes the official C SDK and supplies native functions used through `LibraryImport`. Native callbacks use named `UnmanagedCallersOnly` entries. `host.c` routes the SDK's host-call linker symbol through a managed WIT import to the sole physical `perlin.call` host function.
4. The plugin and SDK are compiled by Roslyn to CIL; NetWasm.Sdk 0.15.1 compiles the reachable IL and links its runtime, GC and the width-specific C archive. `OutputType=CoreModule` avoids a WASI component. Both target widths use ordinary native pointer types (`nuint`/pointer in C#, `uintptr_t`/pointer in C); fixed-size wire lengths remain `uint32_t`.
5. `tools/normalize.py` only renames the import/export strings of a compatible module. It cannot modify signatures, indices, memory or instructions. `verify` enforces the expected Perlin signatures, one nonshared memory, reactor entry, and single import.

## Upstream changes

The reported revision exposes `perlin_subscriptions_hi: () -> i32`. Low/legacy subscription functions return word 0; high returns word 1; indexed subscription exports return their requested word. Update the native mask logic as new events are bound, not by ignoring extra exports. New unknown signatures are deliberate build failures. Use the pinned upstream revision in CI, then explicitly qualify any later revision.

## Add a binding

Use the generated `Perlin*Request`/response types and operations in `native/api.c`, with a bounded arena. Flatten any native struct to simple scalar/pointer-length parameters in `native/interop.c`, and declare the matching `LibraryImport` in `src/Perlin.Api/Api.cs`. Never assume managed object layouts match C. Copy strings and return values to managed storage. Add callback support in `native/events.c`, `PluginBase`, and `tools/managed.py` for new events. Add mock-host tests for request and response bytes and negative statuses.

## Toolchain and deployment

NetWasm is pre-1.0 and uses a separate runtime from desktop .NET. Pin versions and verify the runtime/feature set against actual Perlin engines. In particular, CoreModule supports both widths, but modern exception handling, table/memory64, SIMD and other Wasm features must be accepted by the engine. A green ABI check alone does not establish loadability. The real Wasmtime mock-host test and actual Perlin integration are separate required gates. Keep NetWasm and upstream notices with redistributions as applicable.
