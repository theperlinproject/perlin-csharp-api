#!/usr/bin/env bash
# CI helper: prefer the Binaryen bundled with the activated Emscripten SDK.
# Fallback only on the Ubuntu x86_64 runner to a verified official release.
set -euo pipefail
if command -v wasm-merge >/dev/null; then
  wasm-merge --version
  exit 0
fi
binaryen_root="$(em-config BINARYEN_ROOT 2>/dev/null || true)"
if [[ -n "$binaryen_root" && -x "$binaryen_root/bin/wasm-merge" ]]; then
  "$binaryen_root/bin/wasm-merge" --version
  echo "$binaryen_root/bin" >> "$GITHUB_PATH"
  exit 0
fi
if [[ "$(uname -s)-$(uname -m)" != Linux-x86_64 ]]; then
  echo 'Install Binaryen wasm-merge for this host and add it to PATH.' >&2
  exit 1
fi
version=version_133
archive="binaryen-$version-x86_64-linux.tar.gz"
dir="${RUNNER_TEMP:-/tmp}/perlin-binaryen-$version"
mkdir -p "$dir"
curl --fail --location --retry 3 "https://github.com/WebAssembly/binaryen/releases/download/$version/$archive" -o "$dir/$archive"
printf '%s  %s\n' '2dc9c7813f5375db93d96ead4b78222fcc3e2677bbb832297af4797782a37489' "$dir/$archive" | sha256sum -c -
tar -xzf "$dir/$archive" -C "$dir"
merger="$(find "$dir" -type f -name wasm-merge -print -quit)"
test -n "$merger" && test -x "$merger"
"$merger" --version
echo "$(dirname "$merger")" >> "$GITHUB_PATH"
