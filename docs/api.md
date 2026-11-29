# Starter API and supported C#

## Host API

Every host operation below goes through the official upstream generated C function, not a hand-written replacement for the protocol. `Api.TextEquals` is local and does not call the host. `Status` values are integers from the upstream ABI (`0` success; `-1` unknown operation; `-2` denied; `-3` bad arguments; `-4` unavailable; `-5` not found; `-6` failed). Check the returned status rather than treating zero-valued data as success.

| C# method | Return | Upstream C function | Notes |
|---|---|---|---|
| `Log(string text)` | `int` | `perlin_log` | Info log |
| `Message(string text)` | `int` | `perlin_local_message` | Local client message, not sent to server |
| `Toast(string text, int milliseconds)` | `int` | `perlin_toast` | Client toast |
| `Clock(out long value)` | `int` | `perlin_clock` | Signed 64-bit host clock; use host-defined semantics |
| `PlayerPosition(out double x, out double y, out double z)` | `int` | `perlin_player_state` | Client coordinates; unavailable without a player |
| `RegisterCommand(string name, string usage, string description)` | `int` | `perlin_command_register` | Handle via `OnCommand` |
| `UnregisterCommand(string name)` | `int` | `perlin_command_unregister` | Explicit command removal |
| `RegisterKey(string id, string label, string fallback)` | `int` | `perlin_key_register` | Client key; handle via `OnKey` |
| `TextEquals(string left, string right)` | `bool` | Local helper | Ordinal equality of UTF-8 bytes |

The wrappers initialize outputs to zero on failure. They allocate temporary response data in a fixed scratch arena, reset for every call. Large replies beyond the arena are errors. Neither the SDK nor the guest grants permissions: the upstream host decides whether an operation is available and permitted.

## Plugin events

`public static class Plugin` contains these `public static void` methods. Parameter names are arbitrary, but their types and order are fixed. Only `OnEnable` is required. The compiler subscribes to declared handlers automatically (always including load/unload). Event payloads are decoded by the official C SDK. Invalid/truncated payloads are ignored. Current handlers do not cancel host events.

```csharp
public static void OnEnable() {}
public static void OnDisable() {}
public static void OnTick(float deltaSeconds, ulong tick) {}
public static void OnFrame(float deltaSeconds, float fps, int guiWidth, int guiHeight) {}
public static void OnChatReceived(string sender, string message) {}
public static void OnKey(string id, bool down) {}
public static void OnCommand(string name, string args, ulong player) {}
```

The last command argument is the host-provided player identifier. A client callback may receive zero; do not treat it as a verified player identity. Raw chat fields are not exposed in the initial surface. All callbacks run synchronously. There is no asynchronous scheduling or exception recovery.

## Supported C# subset

This is a genuine subset of C# syntax, not arbitrary CLR execution. The frontend intentionally rejects unsupported syntax and implicit numeric conversions. The reference assembly can be compiled by a normal C# compiler, but that compiler accepts more language features than this AOT frontend. The deployment compiler is authoritative for the supported subset.

- One UTF-8 `.cs` file, `using Perlin;`, optional file-scoped namespace, exactly one `public static class Plugin`.
- Public/private static methods, simple positional parameters, scalar static fields with literal initializers, and initialized local variables.
- `bool`, `int`, `uint`, `long`, `ulong`, `float`, `double`, `string`, and method return `void`. No implicit promotions; use the matching literal suffix (`0L`, `1u`, `1UL`, `0.5f`, `0.0`). Decimal numeric literals only.
- `if` / `else` and `while` blocks; `return`, `break`, `continue`; simple assignment; method call expressions; `out` for already-declared variables passed to a host API.
- `+`, `-`, `*`, `/`, integer `%`, comparisons, `&&`, `||`, `!`. String `==` / `!=` compare UTF-8 text. Method call arguments and operands are lowered in source order; boolean operators short-circuit.
- Normal quoted strings with UTF-8 source text and escapes `\"`, `\\`, `\n`, `\r`, `\t`, `\0`. They are length-prefixed, not NUL-terminated. No string concatenation/interpolation, mutable buffers or UTF-16 indexing. Event strings are borrowed for the current callback; never put them into static storage.

Unsupported (explicitly not yet implemented): `var`, overloads, multiple source files, properties, arrays, structs, enums, classes/instances beyond `Plugin`, inheritance, exceptions, delegates, generics, reflection, LINQ, async/await, NuGet dependencies, most of the BCL, file/network APIs, `for`/`switch`, casts, compound assignments and increment/decrement operators. A normal `.NET` DLL is **not** a Perlin plugin. Integer division errors trap instead of throwing managed exceptions. Native C backend does not supply managed stack traces or GC. The frontend is not intended as a security boundary; the Perlin sandbox remains responsible for executing untrusted guests.

Example stateful callback:

```csharp
private static int elapsed = 0;
public static void OnTick(float dt, ulong tick)
{
    elapsed = elapsed + 1;
    if (elapsed == 20)
    {
        elapsed = 0;
        long now = 0L;
        if (Api.Clock(out now) == Status.Ok)
        {
            Api.Log("Clock query succeeded");
        }
    }
}
```
