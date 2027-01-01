#!/usr/bin/env bash
# Build the standalone Orbit example with the native CelerOS APP1 ABI.
set -euo pipefail
sdk=$(realpath "${1:?Usage: bash platforms/celeros/build.sh /path/to/CelerOS}")
cd "$(dirname "$0")/../.."
mkdir -p build
tmp=$(mktemp -d "$PWD/build/orbit-app1.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
out="$PWD/build/Orbit-APP1"
python3 examples/orbit/models.py "$tmp" --compact
python3 - "$tmp" <<'PY'
from pathlib import Path
import sys
work = Path(sys.argv[1])
data = (work / "models.bin").read_bytes()
(work / "orbit_models.inc").write_text("static constexpr uint8_t models[]={" + ",".join(map(str, data)) + "};\n")
PY
python3 "$sdk/tools/native/build_core.py" --app --target esp32s31 --compact core_app \
    --include "$sdk/tools/native/common" --include "$tmp" --src examples/orbit/main.cpp --src "$sdk/tools/native/runtime.c" --out "$tmp/main.clrn"
mkdir "$tmp/Orbit"
cp examples/orbit/app.json "$tmp/main.clrn" "$tmp/Orbit/"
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
