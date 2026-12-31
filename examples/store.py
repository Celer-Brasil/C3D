"""Empacota exemplos Godot da C3D para a Loja do CelerOS e para o microSD da Guition S31.

    .venv/bin/python examples/store.py mare-alta [pong ...] [--apps-dir PASTA] [--no-app1] [--gdnc BIN]
    .venv/bin/python examples/store.py --native pinpal archipel [--apps-dir PASTA] [--gdnc BIN]
    .venv/bin/python examples/store.py --app1-only pinpal archipel [--gdnc BIN]

Para cada exemplo em examples/<slug>/, lê store.json e:
  1. exporta o perfil ES5 (--zip) e achata a pasta em <apps-dir>/<Nome>/;
  2. reescreve o app.json com nome, pacote, versão, descrição e changelog e acrescenta icon.png;
  3. exporta também o APP1 (--native-app --zip) para instalação direta pelo microSD em build/store/;
  4. roda o app_lint do SDK na pasta da Loja.
Com --native, a pasta da Loja recebe o APP1 (main.clrn: GDScript e árvore compilados pelo GDNC, sem
Duktape) em vez do ES5, e o ZIP do microSD sai da mesma exportação. É o padrão dos jogos desde que o
Hub aceita main.clrn. Com --app1-only, pula a Loja e gera só build/store/<jogo>-app1.zip com o app.json
reescrito.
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

from platforms.godot import export, export_options  # noqa: E402
from platforms.godot.build import sdk_path  # noqa: E402
from platforms.godot.noderun import run_node  # noqa: E402

HERE = Path(__file__).resolve().parent


def profile(project, want_app1, gdnc):
    data = export_options.load(project)
    data.pop("runtime", None)
    if want_app1:
        data["runtime"] = "app1"
        if gdnc:
            os.environ["GDNC"] = str(gdnc)
    return data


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
    export.export(project, tmp / "app1.zip", options=profile(project, True, gdnc))
    with zipfile.ZipFile(tmp / "app1.zip") as archive:
        names = archive.namelist()
        (folder,) = {Path(n).parts[0] for n in names}
        assert all(len(Path(n).parts) == 2 for n in names), names
        archive.extractall(tmp / "app1")
    app = tmp / "app1" / folder
    path = app / "app.json"
    path.write_text(json.dumps(manifest_of(meta, json.loads(path.read_text(encoding="utf-8"))),
                                indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return app


def native_zip(app, meta):
    """ZIP para o microSD: a pasta leva o nome de exibição, como o instalador do cartão espera."""
    bundle = ROOT / "build/store" / f"{meta['packageName'].split('.')[-1]}-app1.zip"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(q.name for q in app.iterdir())
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(app / name, f"{app.name}/{name}")
    with zipfile.ZipFile(bundle) as archive:
        native_bytes = archive.read(f"{app.name}/main.clrn")
    return {"zip": str(bundle), "main.clrn": len(native_bytes), "files": files}


def package(slug, apps_dir, app1, gdnc, native_store=False):
    project = ROOT / "examples" / slug
    meta = json.loads((project / "store.json").read_text(encoding="utf-8"))
    result = {}
    with tempfile.TemporaryDirectory(prefix="c3d-store-") as tmp:
        tmp = Path(tmp)
        # Uma exportação APP1 serve à Loja (--native) e ao cartão.
        native_app = native(project, meta, gdnc, tmp) if app1 or native_store else None
        if native_app is not None:
            result["app1"] = native_zip(native_app, meta)
        if apps_dir is None:
            result.update(folder=None, files=[])
            return result
        if native_store:
            # A Loja recebe o APP1: main.clrn e os bancos, sem uma linha de JS.
            source = native_app
        else:
            # A Loja recebe o perfil ES5: main.js com a árvore, os scripts e o atlas.
            bundle = tmp / "es5.zip"
            export.export(project, bundle, options=profile(project, False, gdnc))
            with zipfile.ZipFile(bundle) as archive:
                names = archive.namelist()
                (folder,) = {Path(n).parts[0] for n in names}
                assert all(len(Path(n).parts) == 2 for n in names), names
                archive.extractall(tmp / "es5")
            source = tmp / "es5" / folder
        target = apps_dir / meta["name"]
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
        manifest_path = target / "app.json"
        manifest_path.write_text(json.dumps(
            manifest_of(meta, json.loads(manifest_path.read_text(encoding="utf-8"))),
            indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
    parser.add_argument("--no-app1", action="store_true")
    parser.add_argument("--app1-only", action="store_true",
                        help="só o pacote nativo para o microSD (sem a pasta da Loja)")
    parser.add_argument("--native", action="store_true",
                        help="a pasta da Loja recebe o APP1 (main.clrn, sem Duktape) em vez do ES5; "
                             "o ZIP do microSD sai da mesma exportação")
    parser.add_argument("--gdnc", type=Path, default=os.environ.get("GDNC"))
    args = parser.parse_args()
    if args.native and (args.app1_only or args.no_app1):
        parser.error("--native não combina com --app1-only nem com --no-app1")
    if args.app1_only:
        for slug in args.slugs:
            result = package(slug, None, True, args.gdnc)
            print(f"APP1 {slug}: {result['app1']}")
        return
    args.apps_dir.mkdir(parents=True, exist_ok=True)
    for slug in args.slugs:
        result = package(slug, args.apps_dir.resolve(), not args.no_app1, args.gdnc, args.native)
        print(f"STORE {slug}: {result['folder']} {result['files']}")
        if "app1" in result:
            print(f"  APP1: {result['app1']}")
    sdk = sdk_path()
    lint = run_node([str(sdk / "tools/app_lint/lint.js"), *(
        str(args.apps_dir.resolve() / json.loads((ROOT / "examples" / s / "store.json").read_text())["name"]) for s in args.slugs)])
    print(lint.stdout[-4000:], lint.stderr[-2000:])
    sys.exit(lint.returncode)


if __name__ == "__main__":
    main()
