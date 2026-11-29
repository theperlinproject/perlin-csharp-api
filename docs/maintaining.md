# Maintaining the SDK

## Architecture

`perlin-api` stays authoritative. In production, `native/perlin_cs.h` includes its `perlin.h`; `native/api.c` uses the official generated request/response types, call wrappers, arenas and status constants. `tools/compiler.py` lowers the supported C# source subset into a C translation unit. The `bindings.json` registry links method signatures to native wrapper symbols and generates `src/Perlin.Api/Api.g.cs` for developer tooling. There are no numeric host operation IDs in the production wrappers.

The generated C code and runtime are linked with Clang/LLD, with `--target=wasm64-unknown-unknown` by default or the corresponding wasm32 target. This gives true pointer-sized C ABI types, while lengths, operation IDs and status codes remain 32-bit. The artifact is a freestanding core reactor with exported memory and an `_initialize` function; there is no command `_start`, WASI dependency, JavaScript or managed runtime.

The project intentionally avoids guessing the exact lifecycle export names. `tools/build.py` compiles a tiny upstream C++ plugin as a **build-time reference only**, or accepts a user-provided reference of the same architecture and upstream revision. `tools/wasm.py` discovers recognized Perlin export signatures, emits matching C exports, and compares the finished module with the reference. The C++ SDK is not used to implement any C# API method or linked into the output. A changed/unknown export fails explicitly. This is a structural check, not proof of host lifecycle semantics; maintainers must verify when enable/disable and subscription queries occur in the actual host. `perlin_init`/`perlin_start`, if present with supported signatures, currently map to an idempotent enable, and `perlin_shutdown`/`perlin_deinit` to disable.

`native/runtime.c` uses a bounded, aligned event allocation buffer rather than a wrapping allocation that could overwrite live payloads. Default event capacity is 1 MiB with 64 concurrent allocations. The host is assumed to serialize callbacks as in the upstream manifest documentation; no arbitrary thread or reentrant host-call support is promised. Temporary host responses use a 128 KiB fixed arena. Adjust only after tests, and do not store pointers into an arena beyond its call.

## Add an operation

1. Identify the request, response, and wrapper in upstream `sdk/perlin_abi.h`; use the matching upstream revision. Check the permission and host support in the schema/API documentation.
2. Declare a C wrapper in `native/perlin_cs.h` and implement it in `native/api.c`. Return the status directly. Prefer fixed-width types, and copy or transform any arena-owned response data before the arena is reused. Never serialize native structure padding or pointer values yourself.
3. Add the public signature and C symbol to `bindings.json`. Use the supported scalar/string types and `out` parameters. Run `python tools/facade.py`. It is a reference assembly, not a runtime implementation.
4. Add positive and negative frontend tests. For host-call coverage, extend the Wasmtime mock to check the official wire encoding and errors. Extend the fixture only to support offline tests, never as an alternate production SDK.
5. Run the wasm32 and wasm64 builds and tests; confirm the API call in actual Perlin before releasing.

## Add an event

Add an entry to `EVENTS` in `tools/compiler.py`: handler name, C# parameter types, official event enum name, payload type suffix, and the decoded C fields. The emitter generates subscription bits and dispatch calls using the official `perlin_decode_event_*` wrappers. Extend `docs/api.md` and the smoke test. Cancellable events need an explicit design for flow results and permissions; the initial handlers always return continue.

## Upgrade upstream and dependencies

Set repository variable `PERLIN_API_REF` to an immutable commit or tag. The initial CI defaults to `main` intentionally so the maintainer sees upstream changes while bootstrapping. For release builds, also pin Emscripten, Wasmtime, and action references to vetted versions/commits. The report records the reference and header hashes; CI logs the checked-out upstream Git SHA. Do not ship if a probe/build/ABI test fails. The reference probe can be replaced with the upstream's own built example via `--reference` if the C++ compiler/toolchain requires special flags.

Verify the exact host ABI on each supported engine, not just Wasmtime. Test installing the same plugin in Perlin with both architectures; exercise enable/disable/reload, commands, chat, key input, malformed events, denied or unavailable calls, and multiple plugins. Confirm the Mods screen identifies the correct bitness and the host does not trap.

## Recommended next work

- **First:** run the workflow against the real C SDK and verify the host lifecycle in Perlin. Pin the upstream revision and toolchains. Add Windows CI and runtime integration tests with actual WasmEdge and wasm3 builds.
- Expand the binding surface with typed player/inventory/world/state, UI, gfx, storage, settings and server APIs. Generate more of the bindings from the upstream schema, keeping all host codecs in C.
- Replace or augment the restricted frontend with a Roslyn syntax/semantic frontend or a vetted C# AOT compiler with real wasm64 support. Add structs/arrays, memory ownership and generics deliberately; do not assume CLR semantics from a C transpiler.
- Once an appropriate full C# runtime supports the same core memory64 ABI, preserve the public API and replace the compiler backend instead of changing the host ABI. Keep memory32 compatibility and measure startup, size and runtime cost.
- Publish the actual supported compiler and SDK packaging (for example, a .NET tool plus project template) after integration testing. No NuGet or release publication is enabled by this starter.
