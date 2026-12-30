"""Compara a minivan de Truck Town no Godot/Jolt e no APP1/Bullet."""

import argparse
import concurrent.futures
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_aot import verify
from tests.godot_character import build_replay
from tests.godot_cubio import checked_blob
from tests.godot_patrol import save_frame

FIXTURE = ROOT / "tests/fixtures/truck_town"
TOUCH = "turn_left,turn_right:accelerate,reverse"
APP = "NTruckDrive"


def download(project, local):
    manifest = json.loads((FIXTURE / "files.json").read_text())

    def fetch(item):
        path, oid = item
        data = checked_blob(local, manifest["revision"], path, oid)
        target = project / path.removeprefix(manifest["prefix"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, manifest["files"].items()))


def drive_fixture(original, project):
    """Keep the authored chassis and driving code. Isolate them from town, sound and VFX."""
    project.mkdir()
    for name in ("project.godot", "icon.webp", "icon.webp.import", "default_bus_layout.tres",
                 "LICENSE.md", "README.md"):
        shutil.copy2(original / name, project)
    shutil.copytree(original / "vehicles", project / "vehicles")
    shutil.copy2(FIXTURE / "road.tscn", project)
    config = project / "project.godot"
    config.write_text(config.read_text().replace(
        "res://car_select/car_select.tscn", "res://road.tscn"
    ).replace('config/name="Truck Town"', 'config/name="Truck Drive"'))
    scene = project / "vehicles/car_base.tscn"
    scene.write_text(scene.read_text().split('[node name="EngineSound"')[0])
    vehicle = project / "vehicles/vehicle.gd"
    s = vehicle.read_text()
    vehicle.write_text(
        s[:s.index("var turbometer")] + "var _steer_target := 0.0\n\n"
        + s[s.index("func _physics_process"):s.index("\t# Engine sound")]
        + s[s.index("\t# Automatically accelerate"):s.index("\tprevious_speed = linear_velocity")]
    )
    camera = project / "vehicles/follow_camera.gd"
    s = camera.read_text()
    camera.write_text(
        "extends Camera3D\n\n" + s[s.index("@export var min_distance"):s.index("var camera_type")]
        + "func _ready() -> void:\n\ttop_level = true\n\nfunc _physics_process(_delta: float) -> void:\n"
        + s[s.index("\t\tvar target"):s.index("\telif camera_type")].replace("\t\t", "\t")
    )
    (project / "c3d.export.json").write_text(json.dumps({
        "version": 1, "runtime": "app1", "touch": TOUCH, "android_renderer": "mobile",
    }, indent=2) + "\n")


def mood_fixture(original, work, out):
    """Replay the actual radio group and independent checkbox without the town loader."""
    project = work / "mood"
    project.mkdir()
    scene = (original / "car_select/car_select.tscn").read_text()
    group = scene[scene.index('[sub_resource type="ButtonGroup"'):scene.index('[sub_resource type="StyleBoxFlat"')]
    root = scene[scene.index('[node name="CarSelect"'):scene.index('[node name="CarContainer"')]
    panel = scene[scene.index('[node name="MoodPanel"'):scene.index('[node name="Audio"')]
    (project / "main.tscn").write_text(
        '[gd_scene format=3]\n[ext_resource type="Script" path="res://main.gd" id="1_jrgrs"]\n'
        + group + root + panel
        + '[node name="Separator" type="HSeparator" parent="."]\n'
        'offset_left = 187.0\noffset_top = 510.0\noffset_right = 837.0\noffset_bottom = 514.0\n'
    )
    (project / "project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="MoodPanel"\nrun/main_scene="res://main.tscn"\n'
        '[display]\nwindow/size/viewport_width=1024\nwindow/size/viewport_height=600\n'
    )
    shutil.copy2(FIXTURE / "mood.gd", project / "main.gd")
    shutil.copy2(FIXTURE / "mood_reference.gd", project / "oracle.gd")
    replay = work / "panel"
    replay.mkdir()
    verify("mood", project, replay)
    for name in ("panel", "selected"):
        save_frame(replay / (name + ".raw"))
        shutil.copy2(replay / (name + ".png"), out)


def run(cmd, work):
    result = subprocess.run(cmd, cwd=work, text=True, capture_output=True, timeout=100)
    if result.returncode or "ERROR:" in result.stderr or "runtime error:" in result.stderr:
        raise RuntimeError(result.stdout[-600:] + result.stderr[-2200:])
    return result.stdout.splitlines()


def compare(ref, actual):
    assert len(ref) == len(actual) == 12
    errors = []
    for a, b in zip(ref, actual):
        assert len(a) == len(b) == 11 and all(map(math.isfinite, a + b))
        assert a[0] == b[0] and a[9] == b[9] == 4
        # Different solvers. Compare travel, speed and signed RPM independently.
        delta = [math.dist(a[1:4], b[1:4]), abs(math.hypot(*a[4:7]) - math.hypot(*b[4:7])),
                 abs(a[7]-b[7]), abs(a[8]-b[8]), abs(a[10]-b[10])]
        assert all(value < limit for value, limit in zip(delta, (1.3, 0.25, 0.02, 1, 8))), (a, b, delta)
        errors.append(delta)
    for rows in (ref, actual):
        assert rows[1][6] > 5 and rows[2][7] > .2 and rows[5][1] > 4
        assert rows[-1][6] < -8 and rows[-1][10] < -400
    print("Truck Drive OK · desvios máximos (m, m/s, rad, N, rpm)", list(map(max, zip(*errors))))
    return errors


def test(work, local, out, all_targets, original_only):
    original = work / "original"
    download(original, local)
    out.mkdir(exist_ok=True, parents=True)
    export = [sys.executable, ROOT / "platforms/godot/export.py"]
    if original_only:
        # Keep this a real failure until the complete upstream project is supported.
        subprocess.run([*export, original, "--native-app", "--zip", out / "town.zip"], check=True)
        return
    mood_fixture(original, work, out)
    project = work / "truck-drive"
    drive_fixture(original, project)
    with zipfile.ZipFile(out / "truck-drive-godot.zip", "w", zipfile.ZIP_DEFLATED) as source:
        for file in sorted(project.rglob("*")):
            if file.is_file():
                source.write(file, file.relative_to(project))
    godot = [os.getenv("GODOT", "godot"), "--headless", "--path", project]
    run([*godot, "--import"], work)
    rows = run([*godot, "--fixed-fps", "120", "--script", FIXTURE / "reference.gd"], work)
    ref = [list(map(float, line.split()[1:])) for line in rows if line.startswith("REF ")]
    args = [*export, project, "--native-app", "--touch", TOUCH]
    bundle = out / "truck-drive.zip"
    if all_targets:
        args += ["--all", out, "--android-renderer", "mobile"]
    else:
        args += ["--zip", bundle]
    env = dict(os.environ, C3D_APP_COMPACT="1", C3D_APP_SCALE="4", C3D_APP_BULLET_KIB="896",
               C3D_APP_SD_ASSETS="1", C3D_AOT_INSPECT=str(work / "inspect"))
    subprocess.run(args, env=env, check=True, timeout=600)

    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None and not any(name.endswith(".js") for name in z.namelist())
        assert json.loads(z.read(APP + "/app.json"))["main"] == "main.clrn"
        assert z.read(APP + "/main.clrn")[112:116] == b"APP1"
        assert z.read(APP + "/assets.bin") == (work / "inspect/assets.bin").read_bytes()
    replay = build_replay(work, FIXTURE / "replay.cpp")
    actual = [list(map(float, line.split())) for line in run([replay], work)]
    errors = compare(ref, actual)
    for raw in work.glob("*.raw"):
        save_frame(raw)
        shutil.copy2(raw.with_suffix(".png"), out)
    (out / "reference.json").write_text(json.dumps(dict(godot=ref, app1=actual, errors=errors), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="Raiz do checkout godot-demo-projects")
    parser.add_argument("--output", type=Path, default=ROOT / "build/truck-town")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--original", action="store_true", help="Tentar exportar a cidade e o menu originais")
    mode.add_argument("--all", action="store_true", help="Gerar também Linux, Windows e Android")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.output.resolve(), args.all, args.original)
