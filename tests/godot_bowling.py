"""PinPal Bowling (MIT). Exporta uma revisão fixa e testa duas jogadas com Bullet."""

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native  # noqa: E402
from platforms.godot import export, export_options  # noqa: E402

REVISION = "960483a126c5ad7c6808f34ec005e07672205f51"
URL = "https://github.com/Dechode/Bowling-Game.git"
FIXTURES = ROOT / "tests/fixtures/pinpal"
PROFILE = export_options.load(FIXTURES)


def verify(project):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=project, text=True).strip()

    if git("rev-parse", "HEAD") != REVISION or git("status", "--porcelain"):
        raise ValueError(f"Use um checkout limpo de {URL} em {REVISION}")


def replay(bundle, work, patched):
    app = work / "app"
    app.mkdir()
    with zipfile.ZipFile(bundle) as package:
        for name in package.namelist():
            part = Path(name)
            if part.parent != Path("GPinPalBowling") or not part.name:
                raise ValueError(f"Entrada inesperada em {bundle}: {name}")
            (app / part.name).write_bytes(package.read(name))
    for name in ("license.json", "c3d.bin", "world.bin", "models.bin", "atlas.png"):
        assert (app / name).stat().st_size > 0
    world = work / "world.node"
    build_native.build(["bullet"], world, host=True)

    def run(steps, *options):
        cmd = [
            "node",
            ROOT / "tests/godot_bowling.js",
            app,
            world,
            str(steps),
            *options,
        ]
        report = subprocess.check_output(cmd, text=True, timeout=45)
        print(report.strip())
        return report

    run(1)
    fast = json.loads(run(8))
    reference = json.loads(run(8, "--reference"))
    assert fast.pop("calls") < reference.pop("calls")
    assert fast == reference, "A otimização alterou o resultado da partida"
    if patched:
        run(1, "--miss")


def replay_native(bundle, work, patched):
    from tests.godot_character import build_replay

    with zipfile.ZipFile(bundle) as z:
        entries = {Path(k).name: z.read(k) for k in z.namelist()}
        assert len(z.namelist()) == 4 and set(entries) == {
            "app.json",
            "license.json",
            "physics-licenses.json",
            "main.clrn",
        }
        assert json.loads(entries["app.json"])["main"] == "main.clrn"
        image = entries["main.clrn"]
        assert image[:4] == b"CLRN" and image[112:116] == b"APP1"
        build_native.check_app_size(struct.unpack_from("<I", image, 8)[0], len(image))
        assert sum(struct.unpack_from("<II", image, 56)) <= 4 * 1024 * 1024
    binary = build_replay(work, Path(__file__).with_suffix(".cpp"))

    def frames(mode):
        output = subprocess.check_output([binary, mode], text=True, timeout=90)
        return [line for line in output.splitlines() if line.startswith("FRAME ")], output

    actual, report = frames("damage")
    expected, _ = frames("full")
    assert len(actual) == len(expected) > 0
    for a, b in zip(actual, expected):
        assert a == b, (a, b)
    if "#define C3D_RETAIN_STRIPS" in (work / "inspect/model.inc").read_text().splitlines():
        damage = re.search(r"DAMAGE partial=(\d+) unchanged=(\d+)", report)
        assert damage and min(map(int, damage.groups())) > 0, report[-200:]
    print(report.splitlines()[-2], len(actual), "frames OK")
    print(report.splitlines()[-1])
    if "#define C3D_SCENE_LIGHTS " in (work / "inspect/model.inc").read_text():
        subprocess.run([binary, "lights"], check=True, timeout=90)
    if patched:
        subprocess.run([binary, "miss"], check=True, timeout=90)


def compare_ui(work, board):
    """Compare actual display captures against the compiled native input sequence."""
    import numpy as np
    from tests.godot_theme import rgb565

    subprocess.run([work / "native", "screens"], cwd=work, check=True, timeout=90)
    for state in ("menu", "credits", "scroll", "end", "page", "returned"):
        expected = np.fromfile(work / (state + ".raw"), dtype=">u2").reshape(600, 1024)
        actual = rgb565(board / (state + ".png"))
        diff = np.count_nonzero(actual != expected)
        print(f"S31 vs APP1 ({state}): {diff} pixels diferentes")
        if diff:
            raise ValueError(f"Captura divergente em {state}")


def device_replay(bundle, work, target, bullet_kib, *, driver=FIXTURES / "profile.cpp",
                  app_name="NPinPalReplay", steps=560):
    """Package the fixed-input diagnostic separately from the playable game."""
    from platforms.godot.aot import spatial

    if target.resolve() == bundle.resolve():
        raise ValueError("Use um ZIP distinto para o replay")
    directory = work / "inspect"
    source = directory / "profile.cpp"
    shutil.copyfile(driver, source)
    module = directory / "profile.clrn"
    sdk = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS"))
    spatial.link(source, sdk / "tools/native/common", module, bullet_kib=bullet_kib, profile_steps=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bundle) as game, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as replay:
        for entry in game.namelist():
            name = Path(entry).name
            data = game.read(entry)
            if name == "main.clrn":
                data = module.read_bytes()
            if name == "app.json":
                info = json.loads(data)
                info.update(name=app_name, packageName="local.c3d." + app_name.lower(),
                            description=f"Teste automático de {steps} passos de física.")
                data = json.dumps(info).encode()
            replay.writestr(app_name + "/" + name, data)


def editor_project(project, output):
    """Package the patched clone, before importing it or running the game."""
    addon = project / "addons/c3d"
    shutil.copytree(export.ADDON, addon, ignore=shutil.ignore_patterns(".godot", ".git", "*~"))
    shutil.copyfile(ROOT / "LICENSE", addon / "LICENSE")
    with (project / "project.godot").open("a", encoding="utf-8") as config:
        config.write('\n[editor_plugins]\nenabled=PackedStringArray("res://addons/c3d/plugin.cfg")\n')
    # The pinned release already has two PC presets. APP1 comes from the
    # portable profile so the user can change it without editing this preset.
    with (project / "export_presets.cfg").open("a", encoding="utf-8") as presets:
        presets.write("\n" + export.PRESET.replace("[preset.0", "[preset.2"))
    output.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(project.rglob("*")):
            relative = path.relative_to(project)
            if relative.parts[0] in (".git", ".godot") or path.name.endswith("~"):
                continue
            if path.is_file():
                archive.write(path, Path(project.name) / relative)


def test(args, work):
    checkout = args.local.resolve() if args.local else work / "bowling"
    if not args.local:
        subprocess.run(["git", "init", "-q", checkout], check=True)
        subprocess.run(
            ["git", "fetch", "-q", "--depth=1", URL, REVISION], cwd=checkout, check=True
        )
        subprocess.run(
            ["git", "checkout", "-q", "--detach", REVISION], cwd=checkout, check=True
        )
    verify(checkout)
    project = checkout
    if args.fix_miss or args.touch_menu:
        # Leave the verified upstream checkout unchanged.
        project = work / "playable" / "bowling"
        subprocess.run(
            ["git", "clone", "--quiet", "--no-local", checkout, project], check=True
        )
        lights = args.lights_menu or args.club
        for enabled, filename in [
            (args.fix_miss, "timeout.patch"),
            (args.touch_menu, "menu.patch"),
            (args.touch_menu, "hud.patch"),
            (args.cover_menu or lights, "cover.patch"),
            (lights, "lights.patch"),
            (args.club, "club.patch"),
            (args.club, "meter.patch"),
        ]:
            if enabled:
                patch = FIXTURES / filename
                subprocess.run(["git", "apply", patch], cwd=project, check=True)
        if args.club:
            shutil.copyfile(FIXTURES.parent / "nine_patch/club.svg", project / "assets/club.svg")
            for art in ("track.svg", "power.svg", "marks.svg"):
                shutil.copyfile(FIXTURES / art, project / "assets" / art)
        if lights:
            for art in ("pins.svg", "glow.svg"):
                shutil.copyfile(FIXTURES.parent / "alpha" / art, project / "assets" / art)
    cmd = [sys.executable, ROOT / "platforms/godot/export.py", project]
    portable = args.native_app and args.touch_menu
    if portable:
        shutil.copyfile(FIXTURES / export_options.FILENAME, project / export_options.FILENAME)
        if args.project_zip:
            editor_project(project, args.project_zip)
    else:
        cmd.extend(["--touch", PROFILE["touch"]])
    if args.all:
        bundle = args.all.resolve() / (project.name + ".zip")
        cmd.extend(["--all", args.all.resolve()])
        if not portable:
            cmd.extend(["--android-renderer", PROFILE["android_renderer"]])
    else:
        bundle = work / "bowling.zip"
        cmd.extend(["--zip", bundle])
    env = os.environ.copy()
    if args.s31_replay:
        env["C3D_PROFILE"] = "1"
    if args.native_app:
        # Practice peaks at 125 nodes including the optional HUD and player.
        # Leave room for the loader on a fragmented S31. The arena includes
        # allocator overhead and temporaries beyond Bullet's live allocations.
        if not portable:
            cmd.append("--native-app")
            export_options.configure(env, {k: PROFILE[k] for k in ("fast_paint", "nodes", "bullet_kib")})
        env["C3D_AOT_INSPECT"] = str(work / "inspect")
    subprocess.run(cmd, check=True, env=env)
    verify(checkout)
    (replay_native if args.native_app else replay)(bundle, work, args.fix_miss)
    if getattr(args, "board_ui", None):
        compare_ui(work, args.board_ui)
    if args.s31_replay:
        budget = int(env.get("C3D_APP_BULLET_KIB", PROFILE["bullet_kib"]))
        device_replay(bundle, work, args.s31_replay, budget)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--native-app",
        action="store_true",
        help="Compilar com GDNC e testar C++ e Bullet sem Duktape",
    )
    parser.add_argument("--local", type=Path, help="Checkout original do PinPal")
    parser.add_argument(
        "--project-zip", type=Path, metavar="ZIP",
        help="Salvar um novo ZIP do projeto Godot editável com addon e perfil APP1",
    )
    parser.add_argument(
        "--touch-menu",
        action="store_true",
        help="Aplicar o menu opcional em português apenas na cópia temporária",
    )
    parser.add_argument(
        "--club",
        action="store_true",
        help="Adicionar o menu ilustrado e o placar NinePatchRect em NPinPalClube",
    )
    parser.add_argument(
        "--lights-menu",
        action="store_true",
        help="Usar ilustração e luzes translúcidas em uma instalação independente NPinPalLuz",
    )
    parser.add_argument(
        "--cover-menu",
        action="store_true",
        help="Usar o fundo com proporção preservada em uma instalação independente NPinPalFit",
    )
    parser.add_argument(
        "--fix-miss",
        action="store_true",
        help="Corrigir a primeira bola curta só na cópia temporária",
    )
    parser.add_argument(
        "--all",
        type=Path,
        help="Salvar também Linux, Windows e APK de teste nesta pasta",
    )
    parser.add_argument(
        "--s31-replay", type=Path, metavar="ZIP",
        help="Gerar também o diagnóstico com entradas fixas na S31",
    )
    parser.add_argument(
        "--board-ui", type=Path, metavar="PASTA",
        help="Conferir seis capturas PNG do menu de toque contra a prévia nativa",
    )
    args = parser.parse_args()
    if args.club and not (args.native_app and args.touch_menu):
        parser.error("--club requer --native-app --touch-menu")
    if args.lights_menu and not (args.native_app and args.touch_menu):
        parser.error("--lights-menu requer --native-app --touch-menu")
    if args.cover_menu and not (args.native_app and args.touch_menu):
        parser.error("--cover-menu requer --native-app --touch-menu")
    if args.project_zip:
        if not (args.native_app and args.touch_menu):
            parser.error("--project-zip requer --native-app --touch-menu")
        if args.project_zip.suffix.lower() != ".zip":
            parser.error("--project-zip requer um arquivo .zip")
        if args.local and args.project_zip.resolve().is_relative_to(args.local.resolve()):
            parser.error("Escolha uma saída fora do projeto original")
        if args.all and args.project_zip.resolve() == args.all.resolve() / "bowling.zip":
            parser.error("Use nomes diferentes para o projeto e o aplicativo S31")
    if args.board_ui and not (args.native_app and args.touch_menu):
        parser.error("--board-ui requer --native-app --touch-menu")
    if args.s31_replay and not (args.native_app and args.touch_menu):
        parser.error("--s31-replay usa as coordenadas de --native-app --touch-menu")
    with tempfile.TemporaryDirectory() as temp:
        test(args, Path(temp))
