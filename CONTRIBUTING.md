# Contributing

Keep the public API idiomatic C# and Perlin's C SDK as the source of truth. Do not introduce a custom C# transpiler or duplicate the wire codec. Read [maintaining](docs/maintaining.md) before adding a host operation or callback.

Run `python -m unittest discover -s tests -p 'test_*.py' -v`, then build the real plugin with `python tools/build.py examples/Hello/Hello.csproj --bits 32` and `--bits 64`. Run the Wasmtime smoke test for each width with its matching upstream reference. A fixture pass is not a substitute for a real compiler or in-game test. Keep the CI matrix green and preserve the original project license and dependency notices.
