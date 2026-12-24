#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
bun install --frozen-lockfile
out=geist_factory/web
for f in pyodide.js pyodide.asm.js pyodide.asm.wasm pyodide-lock.json python_stdlib.zip; do
  cp "node_modules/pyodide/$f" "$out/"
done
cp node_modules/woff2-encoder/dist/index.js "$out/woff2.js"
cp node_modules/woff2-encoder/LICENSE "$out/woff2-LICENSE.txt"
curl -fsSL https://raw.githubusercontent.com/pyodide/pyodide/0.29.3/LICENSE -o "$out/pyodide-LICENSE.txt"
curl -fsSL https://raw.githubusercontent.com/python/cpython/3.13/LICENSE -o "$out/python-LICENSE.txt"
curl -fsSL https://raw.githubusercontent.com/google/woff2/master/LICENSE -o "$out/google-woff2-LICENSE.txt"
