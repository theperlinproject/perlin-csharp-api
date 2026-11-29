# Initial managed API

The `Perlin.Api` project exposes ordinary C# methods and virtual callbacks. All host request serialization and event decoding is performed by the external upstream C SDK. This is a starter binding layer, not the entire upstream API.

## Lifecycle

Derive a class from `Perlin.PluginBase`, identify it via `PerlinPluginType` in the plugin project, and give it a public parameterless constructor. A guest instance retains managed state between serialized callbacks. Override `Subscriptions` to choose optional event categories; load/unload are always subscribed.

| Callback | Parameters |
|---|---|
| `OnEnable()` | None |
| `OnDisable()` | None |
| `OnTick` | `float deltaSeconds, ulong tick` |
| `OnFrame` | `float deltaSeconds, float fps, int guiWidth, int guiHeight` |
| `OnChatReceived` | `string sender, string message` |
| `OnKey` | `string id, bool down` |
| `OnCommand` | `string name, string args, ulong player` |

The `Events` flags are local to this SDK: `None`, `Tick`, `Frame`, `ChatReceived`, `Key`, `Command`. The C bridge translates them to current upstream event IDs and the corresponding low/high bit words. Unsubscribed events are ignored. Event strings are copied to managed UTF-8-decoded strings; pointers do not escape their callback. Exceptions thrown by the managed callbacks are caught and reported if logging is available. A terminal exception escaping those boundaries traps inside the guest instead of requiring NetWasm-specific diagnostic host imports.

## Host operations

All methods below return a signed integer status unless noted. Check `Status.Ok` before using results. See the upstream C SDK for permission and availability restrictions.

| Method | Parameters |
|---|---|
| `Api.Log` | `string text` |
| `Api.Message` | `string text` |
| `Api.Toast` | `string text, int milliseconds` |
| `Api.Clock` | `out long value` |
| `Api.PlayerPosition` | `out double x, out double y, out double z` |
| `Api.RegisterCommand` | `string name, string usage, string description` |
| `Api.UnregisterCommand` | `string name` |
| `Api.RegisterKey` | `string id, string label, string fallback` |
| `Api.TextEquals` | `string left, string right` (returns bool, ordinal comparison) |

`Status` constants: Ok (0), UnknownOp (-1), Denied (-2), BadArguments (-3), Unavailable (-4), NotFound (-5), Failed (-6). Native static assertions catch changes to the upstream values.

Use `System` and compatible libraries supported by the NetWasm profile. Runtime reflection, dynamic assemblies, managed threads and arbitrary desktop host APIs are not portable to this sandbox. See [NetWasm documentation](https://github.com/zion-sati/NetWasm) for limitations. Do not use APIs that introduce extra host imports. The build rejects them to keep the Perlin ABI clean.
