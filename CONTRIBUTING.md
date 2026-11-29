# Contributing

Read [the maintainer guide](docs/maintaining.md) before adding bindings. The upstream C SDK is authoritative. Keep C# signatures in `bindings.json`, regenerate the facade and test both guest architectures. Do not commit generated build artifacts or copied upstream SDK headers. If an upstream ABI check fails, investigate instead of disabling it.

Before opening a pull request:

```sh
python tools/facade.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
dotnet build Perlin.CSharp.sln -c Release
```

Add a minimal example and a test for new language features. Changes to lifecycle, allocation, guest imports, or wire-facing types require actual Perlin integration testing for wasm32 and wasm64. All public API additions should document permissions, status handling and data ownership.
