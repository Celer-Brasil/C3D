#!/usr/bin/env bash
set -eu
sdk=$(realpath "${1:?Caminho do CelerOS}")
cd "$(dirname "$0")/../.."
src=examples/enxame/main.cpp
if [ "${2:-}" = middle ]; then
    src=build/enxame_mid.cpp
    mkdir -p build
    printf '#define SWARM_MIDDLE\n#include "../examples/enxame/main.cpp"\n' > "$src"
fi
out=build/EnxameLP
mkdir -p "$out"
cp examples/enxame/app.json "$out/"
python3 "$sdk/tools/native/build_core.py" --target esp32s31 --compact core_app --app \
    --include "$sdk/tools/native/common" --src "$src" --out "$out/main.clrn"
python3 - "$out/main.clrn" <<'PY'
import sys
with open(sys.argv[1], 'r+b') as f:
    f.seek(124)
    assert f.read(4) == bytes(4)
    f.seek(124)
    f.write(b'JOB1')
PY
