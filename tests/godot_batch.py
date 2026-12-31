"""Teste opcional no editor, com templates Linux, Windows e Android instalados."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def test_editor(out, physics=None, dynamics=False, native_app=None, profile=None, geometry=False):
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "Events"
        fixture = "mixed_physics" if dynamics else "canvas"
        shutil.copytree(profile or native_app or physics or ROOT / "tests/fixtures" / fixture, project,
                        ignore=shutil.ignore_patterns(".godot", ".git"))
        addons = project / "addons"
        shutil.copytree(ROOT / "examples/godot/addons/c3d", addons / "c3d")
        harness = addons / "test"
        harness.mkdir()
        shutil.copy2(ROOT / "tests/batch_editor.gd", harness)
        (harness / "plugin.cfg").write_text(
            '[plugin]\nname="Test"\ndescription="Export test"\nauthor="C3D"\nversion="1"\nscript="batch_editor.gd"\n'
        )
        with (project / "project.godot").open("a") as cfg:
            cfg.write(
                '\n[editor_plugins]\nenabled=PackedStringArray("res://addons/c3d/plugin.cfg", "res://addons/test/plugin.cfg")\n'
            )
        env = dict(os.environ, C3D_ROOT=str(ROOT), XDG_CONFIG_HOME=str(Path(tmp) / "config"))
        godot = ["godot", "--path", str(project)]
        subprocess.run([*godot, "--headless", "--import"], env=env, check=True, timeout=90)
        out.mkdir()
        env["C3D_BATCH_TEST"] = str(out)
        if geometry:
            saved = project / "c3d.export.json"
            saved.write_text(json.dumps(dict(version=1, runtime="app1", triangle_budget=12000, raster_triangles=4600)))
            env["C3D_BATCH_PROFILE"] = "geometry"
            run = subprocess.run([*godot, "--headless", "--editor"], env=env, check=True, timeout=60,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            print(run.stdout)
            assert "GEOMETRY OK" in run.stdout and "SCRIPT ERROR" not in run.stdout
            assert json.loads(saved.read_text())["triangle_budget"] == 11000
            return
        if native_app:
            env["C3D_BATCH_APP"] = "1"
        elif dynamics:
            env["C3D_BATCH_DYNAMICS"] = "1"
        elif physics:
            env["C3D_BATCH_PHYSICS"] = "1"
        display = (
            ["--single-window", "--rendering-method", "gl_compatibility"]
            if os.environ.get("C3D_BATCH_DISPLAY")
            else ["--headless"]
        )
        if profile:
            env.pop("C3D_ROOT")
            compiler = env.pop("GDNC", None) or shutil.which("gdnc")
            if not compiler:
                raise ValueError("Defina GDNC ou instale gdnc no PATH")
            saved_options = profile / "c3d.export.json"
            settings = json.loads(saved_options.read_text()) if saved_options.exists() else {}
            compact = settings.get("compact_runtime", False)
            if settings.get("sd_assets"):
                env["C3D_BATCH_SD"] = "1"
            if compact:
                env["C3D_BATCH_COMPACT"] = str(settings["bullet_kib"])
            for key in ("C3D_APP_SD_ASSETS", "C3D_APP_COMPACT", "C3D_APP_RECYCLE", "C3D_APP_INSTANCES", "C3D_TOUCH", "C3D_NATIVE_APP", "C3D_APP_FAST_PAINT", "C3D_APP_NODES",
                        "C3D_APP_BULLET_KIB", "C3D_PROFILE"):
                env.pop(key, None)
            saved = subprocess.run(
                [*godot, "--editor", *display, "--max-fps", "30"],
                env=dict(env, C3D_BATCH_PROFILE="save", TEST_C3D_ROOT=str(ROOT),
                         TEST_GDNC=str(Path(compiler).resolve())),
                timeout=90, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
            if saved.returncode or "PROFILE Opções salvas" not in saved.stdout or "SCRIPT ERROR:" in saved.stdout:
                raise RuntimeError(saved.stdout)
            expected = profile / "c3d.export.json" if compact else ROOT / "tests/fixtures/pinpal/c3d.export.json"
            assert json.loads((project / expected.name).read_text()) == json.loads(expected.read_text())
            env["C3D_BATCH_PROFILE"] = "restore"
        proc = subprocess.run(
            [*godot, "--editor", *display, "--max-fps", "30"],
            env=env,
            timeout=360,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(proc.stdout)
        if proc.returncode or "BATCH OK" not in proc.stdout or "SCRIPT ERROR:" in proc.stdout:
            raise RuntimeError("Falha na exportação pelo editor")
        if native_app or profile:
            with zipfile.ZipFile(out / "Events.zip") as z:
                package = "NArchipel" if profile and compact else "NPinPalBowling"
                image = z.read(package + "/main.clrn")
                assert image[:4] == b"CLRN" and image[112:116] == b"APP1"
                assert not any(name.endswith(".js") for name in z.namelist())
                if profile:
                    assert (package + "/assets.bin" in z.namelist()) == settings.get("sd_assets", False)
            if not profile:
                return
        if dynamics:
            assert "Física · Box2D + Bullet · 60 Hz" in proc.stdout
            with zipfile.ZipFile(out / "Events.zip") as z:
                assert z.read("GDualLab/world.bin")[124:128] == b"JOB1"
                assert z.read("GDualLab/c3d.bin").startswith(b"CLRN")
            return
        for suffix, magic in [("exe", b"MZ"), ("x86_64", b"\x7fELF")]:
            with (out / ("Events." + suffix)).open("rb") as binary:
                assert binary.read(len(magic)) == magic
        with zipfile.ZipFile(out / "Events.zip") as z:
            if physics:
                assert z.read("GKinematicCharacter2D/world.bin").startswith(b"CLRN")
                assert b'"touch":[["move_left"' in z.read("GKinematicCharacter2D/scenes.js")
            elif not profile:
                assert "GC3DEvents/main.js" in z.namelist()
        with zipfile.ZipFile(out / "Events.apk") as z:
            assert "AndroidManifest.xml" in z.namelist()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--geometry", action="store_true", help="Testar orçamento de triângulos e buffer no editor")
    mode.add_argument("--dynamics", action="store_true", help="Testar seleção automática de Box2D e Bullet no editor")
    mode.add_argument("--physics", type=Path, help="Pasta do projeto kinematic_character para testar CLRN")
    mode.add_argument("--native-app", type=Path, help="Pasta do PinPal para testar APP1 com GDNC")
    mode.add_argument("--profile", type=Path, help="Salvar opções do PinPal ou Archipel com joystick, reabrir e exportar os quatro destinos")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        test_editor(Path(folder) / "export", args.physics, args.dynamics, args.native_app, args.profile, args.geometry)
