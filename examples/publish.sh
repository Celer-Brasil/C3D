#!/usr/bin/env bash
# Empacota exemplos Godot na pasta da Loja e valida (ou publica) pelo celerhub.
#   bash examples/publish.sh mare-alta pong ...         empacota em ../CelerOS-OpenApps/apps e roda o --dry
#   bash examples/publish.sh --publicar mare-alta ...  publica; exige o commit dos pacotes antes
#   bash examples/publish.sh --native pinpal ...       a Loja recebe o APP1 (main.clrn) em vez do ES5
# O token vem de CelerOS-Server/env/env.sh (CELER_HUB_TOKEN, escopo apps).
set -euo pipefail
cd "$(dirname "$0")/.."
apps="${CELEROS_OPENAPPS:-$PWD/../CelerOS-OpenApps}"
hub="${CELEROS_DIR:-$PWD/../CelerOS}"
if [ "${1:-}" = "--publicar" ]; then mode=(); shift; else mode=(--dry); fi
if [ "${1:-}" = "--native" ]; then perfil=(--native); shift; else perfil=(--no-app1); fi
.venv/bin/python examples/store.py "$@" --apps-dir "$apps/apps" "${perfil[@]}"
folders=()
for slug in "$@"; do
    name=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['name'])" "examples/$slug/store.json")
    folders+=("$apps/apps/$name")
done
# shellcheck disable=SC1091
set -a; . "$PWD/../CelerOS-Server/env/env.sh"; set +a
# O celerhub chama o node do PATH; o Node 24 deste host cai (SIGSEGV) nas threads da V8.
# --single-threaded e o que resolve (o --jitless nao): mesma repeticao do noderun.py da C3D.
wrap=$(mktemp -d); printf '#!/usr/bin/env bash\nexec /usr/bin/node --single-threaded "$@"\n' > "$wrap/node"; chmod +x "$wrap/node"
PATH="$wrap:$PATH" python3 "$hub/tools/celerhub.py" publish "${mode[@]}" --sem-strip "${folders[@]}"
status=$?; rm -rf "$wrap"; exit $status
