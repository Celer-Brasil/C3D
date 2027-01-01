"""Empacota exemplos Godot da C3D para a Loja do CelerOS e para o microSD da Guition S31.

    .venv/bin/python examples/store.py mare-alta pong [--apps-dir PASTA] [--gdnc BIN]
    .venv/bin/python examples/store.py --app1-only pinpal archipel [--gdnc BIN]

O mesmo binário APP1 serve à Loja e ao cartão. Use --store-only para preparar
só as pastas da Loja ou --app1-only para gerar apenas os ZIPs em build/store/.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from platforms.godot import export  # noqa: E402
from platforms.godot.archive import archive, validate_app1  # noqa: E402
from platforms.godot.build import sdk_path  # noqa: E402
from platforms.godot.noderun import run_node  # noqa: E402

HERE = Path(__file__).resolve().parent


def icon(project, out):
    godot = os.environ.get("GODOT", "godot")
    out = out.resolve()
    subprocess.run([godot, "--headless", "--path", str(project), "--import"], check=True, timeout=300,
                   capture_output=True)
    subprocess.run([godot, "--headless", "--path", str(project), "-s", str(HERE / "icon.gd"), "--", str(out)],
                   check=True, capture_output=True, timeout=120)


def manifest_of(meta, manifest):
    manifest.update(
        name=meta["name"], packageName=meta["packageName"], version=meta["version"],
        author=meta.get("author", "CelerOS"), description=meta["description"],
        changelog=meta["changelog"], type="Game", category=meta.get("category", "Arcade"))
    return manifest


def native(project, meta, gdnc, tmp):
    """Exporta o APP1 (GDScript e árvore compilados em C++/RISC-V) e devolve a pasta achatada
    do pacote com o app.json reescrito: é o que a Loja recebe e o que vai no ZIP do microSD."""
    if gdnc:
        os.environ["GDNC"] = str(gdnc)
    export.export(project, tmp / "app1.zip")
    with zipfile.ZipFile(tmp / "app1.zip") as archive:
        names = archive.namelist()
        (folder,) = {Path(n).parts[0] for n in names}
        assert all(len(Path(n).parts) == 2 for n in names), names
        archive.extractall(tmp / "app1")
    app = tmp / "app1" / folder
    path = app / "app.json"
    path.write_text(json.dumps(manifest_of(meta, json.loads(path.read_text(encoding="utf-8"))),
                                indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    validate_app1(app)
    return app


def native_zip(app, meta):
    """ZIP para o microSD: a pasta leva o nome de exibição, como o instalador do cartão espera."""
    bundle = ROOT / "build/store" / f"{meta['packageName'].split('.')[-1]}-app1.zip"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(q.name for q in app.iterdir())
    archive(app, bundle)
    return {"zip": str(bundle), "main.clrn": (app / "main.clrn").stat().st_size, "files": files}


def package(slug, apps_dir, write_zip, gdnc):
    project = ROOT / "examples" / "games" / slug
    meta = json.loads((project / "store.json").read_text(encoding="utf-8"))
    result = {}
    with tempfile.TemporaryDirectory(prefix="c3d-store-") as tmp:
        tmp = Path(tmp)
        source = native(project, meta, gdnc, tmp)
        if write_zip:
            result["app1"] = native_zip(source, meta)
        if apps_dir is None:
            result.update(folder=None, files=[])
            return result
        target = apps_dir / meta["name"]
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
        icon(project, target / "icon.png")
        size = (target / "icon.png").stat().st_size
        assert size <= 16 * 1024, f"icon.png com {size} B passa de 16 KiB"
        files = sorted(p.name for p in target.iterdir())
    result.update(folder=str(target), files=files)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("slugs", nargs="+")
    parser.add_argument("--apps-dir", type=Path, default=ROOT.parent / "CelerOS-OpenApps" / "apps")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--store-only", action="store_true", help="só a pasta APP1 da Loja")
    mode.add_argument("--app1-only", action="store_true", help="só o ZIP APP1 para o microSD")
    parser.add_argument("--native", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--gdnc", type=Path, default=os.environ.get("GDNC"))
    args = parser.parse_args()
    if args.app1_only:
        for slug in args.slugs:
            result = package(slug, None, True, args.gdnc)
            print(f"APP1 {slug}: {result['app1']}")
        return
    args.apps_dir.mkdir(parents=True, exist_ok=True)
    for slug in args.slugs:
        result = package(slug, args.apps_dir.resolve(), not args.store_only, args.gdnc)
        print(f"STORE {slug}: {result['folder']} {result['files']}")
        if "app1" in result:
            print(f"  APP1: {result['app1']}")
    sdk = sdk_path()
    lint = run_node([str(sdk / "tools/app_lint/lint.js"), *(
        str(args.apps_dir.resolve() / json.loads((ROOT / "examples" / "games" / s / "store.json").read_text())["name"]) for s in args.slugs)])
    print(lint.stdout[-4000:], lint.stderr[-2000:])
    sys.exit(lint.returncode)


if __name__ == "__main__":
    main()
