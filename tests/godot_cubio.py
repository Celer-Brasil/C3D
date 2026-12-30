"""Compare Cubio in Godot and native C3D with motion, camera and moving platforms."""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_character import build_replay  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/cubio"
TOUCH = (
    "move_left,move_right,move_forward:move_back,jump,move_forward+jump,reset_position"
)
APP = "NKinematicCharacter3D"


def checked_blob(local, revision, path, oid):
    if local:
        data = (local / path).read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/godotengine/godot-demo-projects/{revision}/{path}"
        with urllib.request.urlopen(url, timeout=40) as f:
            data = f.read()
    if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != oid:
        raise ValueError("Arquivo diferente da revisão de referência: " + path)
    return data


def copy_project(local, project, fixture=FIXTURE):
    lock = json.loads((fixture / "files.json").read_text())
    prefix = lock.get("prefix", "3d/kinematic_character/")
    for path, oid in lock["files"].items():
        data = checked_blob(local, lock["revision"], path, oid)
        target = project / path.removeprefix(prefix)
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)


def samples(cmd):
    run = subprocess.run(cmd, check=True, text=True, capture_output=True, timeout=90)
    if "ERROR:" in run.stderr or "runtime error:" in run.stderr:
        raise ValueError(run.stderr)
    rows = [
        json.loads(s[6:]) for s in run.stdout.splitlines() if s.startswith("CUBIO ")
    ]
    assert len(rows) == 9 and all(len(row) == 11 for row in rows), rows
    return rows


def platformer_camera(local, target):
    """Use the upstream script unchanged, retaining the destination resource UID."""
    revision = json.loads((FIXTURE / "files.json").read_text())["revision"]
    path = "3d/platformer/player/follow_camera.gd"
    target.write_bytes(
        checked_blob(local, revision, path, "d8c0dbad6eadccb3101aab21de022ba5786d267f")
    )


def add_altitude(project):
    for name in ("altitude.tscn", "altitude.gd"):
        shutil.copyfile(FIXTURE / name, project / "player" / name)
    scene = project / "player/cubio.tscn"
    data = scene.read_text().replace(
        "[ext_resource",
        '[ext_resource type="PackedScene" path="res://player/altitude.tscn" id="hud"]\n\n[ext_resource',
        1,
    )
    data = data.replace(
        "Thank You, Cubio! But the Princess is in Another Demo!", "Você chegou ao topo!"
    )
    scene.write_text(
        data + '\n[node name="Altitude" parent="." instance=ExtResource("hud")]\n'
    )


def test(work, local, output, camera=False):
    project = work / "cubio"
    copy_project(local, project)
    app = APP
    if camera:
        platformer_camera(local, project / "player/follow_camera.gd")
        add_altitude(project)
        config = project / "project.godot"
        config.write_text(
            config.read_text().replace(
                'config/name="Kinematic Character 3D"', 'config/name="Cubio Orbit"'
            )
        )
        app = "NCubioOrbit"
        (project / "c3d.export.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "runtime": "app1",
                    "touch": TOUCH,
                    "android_renderer": "mobile",
                    "fast_paint": True,
                },
                indent=2,
            )
            + "\n"
        )
        if output:
            output.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(
                output / "cubio-godot.zip", "w", zipfile.ZIP_DEFLATED
            ) as archive:
                for file in sorted(project.rglob("*")):
                    if file.is_file():
                        archive.write(file, file.relative_to(project))
    godot = [os.environ.get("GODOT", "godot"), "--headless", "--path", project]
    subprocess.run([*godot, "--import"], check=True, timeout=90)
    ref = samples([*godot, "--fixed-fps", "120", "--script", FIXTURE / "reference.gd"])
    cmd = [
        sys.executable,
        ROOT / "platforms/godot/export.py",
        project,
        "--native-app",
        "--touch",
        TOUCH,
    ]
    if output:
        bundle = output / "cubio.zip"
        cmd.extend(["--all", output, "--android-renderer", "mobile"])
    else:
        bundle = work / "cubio.zip"
        cmd.extend(["--zip", bundle])
    subprocess.run(
        cmd,
        env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")),
        check=True,
        timeout=360,
    )
    with zipfile.ZipFile(bundle) as z:
        assert len(z.namelist()) == 4 and z.testzip() is None
        assert not any(name.endswith(".js") for name in z.namelist())
        assert json.loads(z.read(app + "/app.json"))["main"] == "main.clrn"
        binary = z.read(app + "/main.clrn")
        assert binary[:4] == b"CLRN" and binary[112:116] == b"APP1"
    replay = build_replay(work, FIXTURE / "replay.cpp")
    actual = samples([replay, "--hud"] if camera else [replay])
    errors = []
    for row, expected in zip(actual, ref):
        assert row[0] == expected[0] and row[9:] == expected[9:], (row, expected)
        errors.append(
            [math.dist(row[i:j], expected[i:j]) for i, j in [(1, 4), (4, 7), (7, 9)]]
        )
    assert ref[1][2] > 2.9 and ref[-1][-1] == 1 and ref[3][9] == 1
    assert all(x < 0.01 for row in errors for x in row), errors
    print(
        "Cubio OK, desvios máximos em metros (personagem, câmera, plataformas)",
        list(map(max, zip(*errors))),
    )
    if output:
        (output / "reference.json").write_text(
            json.dumps(dict(godot=ref, app1=actual, errors=errors), indent=2)
        )
        (output / "LICENSE.md").write_bytes((project / "LICENSE.md").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Raiz do checkout godot-demo-projects"
    )
    parser.add_argument(
        "--all", type=Path, help="Exportar também Linux, Windows e APK de teste"
    )
    parser.add_argument(
        "--platformer-camera",
        action="store_true",
        help="Usar a câmera do Platformer 3D e o medidor de altitude",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.all, args.platformer_camera)
