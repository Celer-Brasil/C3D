#!/usr/bin/env bash
# Package Orbit using the native SDK from a CelerOS checkout.
set -euo pipefail
cd "$(dirname "$0")/../.."
sdk="${1:?Usage: bash platforms/celeros/build.sh /path/to/CelerOS}"
builder="$sdk/tools/native/build_core.py"
out="$PWD/build/Orbit"
opts=(--target esp32s31 --io --video)
if python3 "$builder" --help | grep -q -- '--swap'; then
    opts+=(--swap)
fi
python3 examples/orbit/models.py "$out" --compact
cp c3d.js orbit.js examples/orbit/{app.json,main.js} "$out/"
python3 "$builder" "${opts[@]}" --src examples/orbit/core.cpp --out "$out/c3d.bin"
node "$sdk/tools/app_lint/lint.js" "$out"
