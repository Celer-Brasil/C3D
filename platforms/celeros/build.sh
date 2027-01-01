#!/usr/bin/env bash
# Build the standalone Orbit example with the native CelerOS APP1 ABI.
set -euo pipefail
sdk=$(realpath "${1:?Usage: bash platforms/celeros/build.sh /path/to/CelerOS}")
cd "$(dirname "$0")/../.."
if [[ -x .venv/bin/python ]]; then export PATH="$PWD/.venv/bin:$PATH"; fi
mkdir -p build
tmp=$(mktemp -d "$PWD/build/orbit-app1.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
out="$PWD/build/Orbit-APP1"
python3 examples/orbit/models.py "$tmp" --compact --app1
if [[ -n "${C3D_TEST_ORBIT:-}" ]]; then
    c++ -std=c++17 -O2 -I"$tmp" -I"$sdk/tools/native/common" tests/orbit_app.cpp -o "$tmp/replay"
    "$tmp/replay"
fi
mkdir "$tmp/Orbit"
cp examples/orbit/app.json "$tmp/models.bin" "$tmp/Orbit/"
CELEROS_ROOT="$sdk" python3 - "$tmp" <<'BUILD'
from pathlib import Path
import sys
from platforms.godot.addon_app import compile_app
compile_app(Path(sys.argv[1]) / "Orbit", Path("examples/orbit/main.cpp"))
BUILD
node "$sdk/tools/app_lint/lint.js" "$tmp/Orbit"
python3 - "$tmp/Orbit" "$out" <<'PY'
from pathlib import Path
import shutil
import sys
from platforms.godot.archive import validate_app1
app, out = map(Path, sys.argv[1:])
validate_app1(app)
if out.is_symlink() or (out.exists() and any(p.is_symlink() or not p.is_file() or
        not (app / p.name).is_file() for p in out.iterdir())):
    raise SystemExit(f"Unexpected files in {out}")
shutil.copytree(app, out, dirs_exist_ok=True)
print(out)
PY
