"""Build the playable APP1 examples from Godot projects, verify the ZIPs offline."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import godot_crossing
import godot_elements
import godot_fauna
import godot_gate
import godot_limbo
import godot_vael
from godot_vael import ROOT, build
from s31_addons import instrument

SCENES = (
    "Bosque",
    "Bioma",
    "Clima",
    "Rio",
    "Fauna",
    "Vila",
    "Mata",
    "Arena",
    "Ritos",
    "Socalco",
    "Travessia",
)


def extract(name, work):
    if name == "Socalco":
        return godot_gate.capture(work)
    if name == "Fauna":
        return godot_fauna.capture(work)[0]
    if name in ("Arena", "Ritos"):
        godot_limbo.godot(work, "scene", ["witch"] if name == "Ritos" else ["goblin", "goblin-brute"])
        return json.loads((work / "arena.json").read_text())
    if name in ("Bioma", "Clima", "Bosque"):
        godot_elements.capture(work)
        if name == "Clima":
            return json.loads((work / "Auto.json").read_text())
        if name == "Bosque":
            shutil.copyfile(ROOT / "tests/fixtures/bosque.tscn", work / "game/bosque.tscn")
        script = "forest_scene.gd" if name == "Bosque" else "addons_scene.gd"
        result = subprocess.run(
            [
                "godot",
                "--headless",
                "--path",
                work / "game",
                "-s",
                ROOT / "tests" / script,
                "--",
                work / "scene.json",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        if result.returncode or "ERROR:" in result.stdout:
            raise AssertionError(result.stdout)
        return json.loads((work / "scene.json").read_text())
    return godot_vael.extract(work, outside=name != "Vila", river=name == "Rio", crossing=name == "Travessia")


def route(name):
    if name == "Travessia":
        return godot_crossing.route()
    if name in ("Vila", "Mata"):
        return ([[116, 265], None] if name == "Mata" else []) + godot_vael.trace()
    if name == "Socalco":
        return (
            [{"buttons": 1}]
            + [None] * 6
            + [{"buttons": 1}]
            + [None] * 16
            + [{"dpad": 1}] * 28
            + [{"buttons": 1}]
            + [None] * 16
            + [{"dpad": 1}] * 38
            + [{"dpad": 4}] * 43
        )
    if name == "Bosque":
        return [[512 + t, 300] for t in range(-120, 121, 2)] + [None]
    if name in ("Arena", "Ritos"):
        return (
            [None] * 15
            + [[230, 551], None, {"buttons": 4}, None, {"key": 21, "down": True}, {"key": 21, "down": False}]
            + [None] * 10
            + [{"buttons": 1}, None]
            + [{"dpad": 8}] * 6
            + [[772, 550], None]
            + [None] * 19
            + [{"dpad": 2}] * 6
            + [[650, 550]] * 13
            + [None] * 30
        )
    return [None]


def verify(path):
    root = path.stem + "/"
    with ZipFile(path) as archive:
        assert sorted(archive.namelist()) == [root + "app.json", root + "main.clrn"]
        manifest = json.loads(archive.read(root + "app.json"))
        assert manifest["main"] == "main.clrn" and manifest["name"] == path.stem
        code = archive.read(root + "main.clrn")
        assert code[:4] == b"CLRN" and code[112:116] == b"APP1" and code[124:128] == b"JOB1"
        assert struct.unpack_from("<I", code, 20)[0] == 1
        assert hashlib.sha256(code[128:]).digest() == code[80:112]
        return {name: archive.read(name) for name in archive.namelist()}


def combine(out):
    target = out.parent / "VaelGo-APP1-S31.zip"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / target.name
        with ZipFile(path, "w") as result:
            for name in SCENES:
                with ZipFile(out / (name + ".zip")) as part:
                    data = verify(out / (name + ".zip"))
                    for info in part.infolist():
                        result.writestr(info, data[info.filename], compress_type=ZIP_DEFLATED)
        with ZipFile(path) as result:
            assert len(result.namelist()) == 2 * len(SCENES) and result.testzip() is None
        path.replace(target)
    print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=SCENES)
    parser.add_argument("--bench", type=Path, help="Nova pasta VaelBench... para o benchmark da cena")
    parser.add_argument("--frames", type=int, default=270)
    args = parser.parse_args()
    if args.bench and not args.scene:
        parser.error("--bench requer --scene")
    out = ROOT / "build/vael-app1"
    out.mkdir(parents=True, exist_ok=True)
    for name in [args.scene] if args.scene else SCENES:
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            work = Path(tmp)
            scene = extract(name, work)
            scene["name"] = name
            assert build.addon_app.required(scene)
            if args.bench:
                target = work / args.bench.name
                if args.bench.exists() or args.bench.is_symlink():
                    raise FileExistsError(args.bench)
                instrument(scene, target, args.frames, route(name))
                shutil.move(target, args.bench)
                return
            path = out / (name + ".zip")
            build.build(scene, False, path=path)
            verify(path)
    if not args.scene:
        combine(out)


if __name__ == "__main__":
    main()
