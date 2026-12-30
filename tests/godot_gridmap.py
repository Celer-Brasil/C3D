"""Exercise the complete GridMap embedded in Godot's Platformer 3D stage."""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_character import build_replay  # noqa: E402
from tests.godot_cubio import TOUCH, add_altitude, copy_project, platformer_camera  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/platformer_grid"


def prepare(work, local):
    project = work / "game"
    copy_project(local, project)
    copy_project(local, work / "source", FIXTURE)
    shutil.copytree(work / "source/stage", project / "stage")
    platformer_camera(local, project / "player/follow_camera.gd")
    # Preserve the level's cell overrides, including all rotations and ramps.
    stage = (project / "stage/stage.tscn").read_text()
    grid = stage[stage.index('[node name="GridMap"') :].split("\n[node ", 1)[0]
    spawn = (
        (work / "source/game.tscn")
        .read_text()
        .split('[node name="Player"', 1)[1]
        .splitlines()[1]
    )
    assert spawn.startswith("transform = Transform3D(")
    # The demo cube's origin is its center, whereas Player's is at its feet.
    spawn = spawn.replace("-3.84189", "-3.39189")
    (project / "level.tscn").write_text(f"""[gd_scene format=3]
[ext_resource type="PackedScene" path="res://stage/grid_map.scn" id="1_t0f53"]
[ext_resource type="PackedScene" path="res://player/cubio.tscn" id="2"]

[node name="Course" type="Node3D"]

{grid}
[node name="Cubio" parent="." instance=ExtResource("2")]
{spawn}

[node name="Sun" type="DirectionalLight3D" parent="."]
rotation = Vector3(-0.9, 0.5, 0)
""")
    config = project / "project.godot"
    config.write_text(
        config.read_text()
        .replace('config/name="Kinematic Character 3D"', 'config/name="Ridge"')
        .replace(
            "3d/default_gravity=13.0",
            "3d/default_gravity=22.0\ncommon/max_physics_steps_per_frame=16",
        )
    )
    (project / "c3d.export.json").write_text(
        json.dumps(
            {
                "version": 1,
                "runtime": "app1",
                "touch": TOUCH,
                "android_renderer": "mobile",
                "fast_paint": True,
                "scale": 2,
                "profile": True,
                "nodes": 48,
            },
            indent=2,
        )
        + "\n"
    )
    # Match Platformer's jump, horizontal velocity and recovery height.
    player = project / "player/cubio.gd"
    player.write_text(
        player.read_text()
        .replace("MAX_SPEED = 3.5", "MAX_SPEED = 6.0")
        .replace("JUMP_SPEED = 6.5", "JUMP_SPEED = 12.5")
        .replace("global_position.y < -6.0", "global_position.y < -12.0")
    )
    add_altitude(project)
    scene = project / "player/cubio.tscn"
    scene.write_text(scene.read_text().replace("2, 0.5, 0.913381)", "0, 2.0, 2.0)"))
    hud = project / "player/altitude.tscn"
    hud.write_text(
        hud.read_text()
        .replace("ALTITUDE", "AVANÇO")
        .replace("2 / 14 m", "0 / 60 m")
        .replace("max_value = 14.0", "max_value = 60.0")
        .replace("value = 2.0", "value = 0.0")
    )
    shutil.copyfile(FIXTURE / "route.gd", project / "player/altitude.gd")
    return project


def rows(log, tag):
    return [
        json.loads(line[len(tag) + 1 :])
        for line in log.splitlines()
        if line.startswith(tag + " ")
    ]


def test(work, local, output):
    project = prepare(work, local)
    if output:
        output.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(
            output / "ridge-godot.zip", "w", zipfile.ZIP_DEFLATED
        ) as z:
            for path in sorted(project.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(project))
        shutil.copyfile(project / "LICENSE.md", output / "LICENSE.md")
    godot = [os.getenv("GODOT", "godot"), "--headless", "--path", project]
    subprocess.run([*godot, "--import"], check=True, timeout=90)
    reference = subprocess.run(
        [*godot, "--fixed-fps", "120", "--script", FIXTURE / "reference.gd"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        timeout=90,
    ).stdout
    cells = rows(reference, "CELL")
    assert len(cells) == 2921
    bundle = (output or work) / "game.zip"
    options = ["--all", output] if output else ["--zip", bundle]
    subprocess.run(
        [
            sys.executable,
            ROOT / "platforms/godot/export.py",
            project,
            "--native-app",
            *options,
        ],
        check=True,
        timeout=420,
        env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")),
    )
    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None and not any(n.endswith(".js") for n in z.namelist())
        assert json.loads(z.read("NRidge/app.json"))["main"] == "main.clrn"
        binary = z.read("NRidge/main.clrn")
        assert binary[:4] == b"CLRN" and binary[112:116] == b"APP1"
    replay = build_replay(work, FIXTURE / "replay.cpp")
    points = "".join(f"{x} {y} {z}\n" for _, x, y, z, _ in cells)
    native = subprocess.run(
        [replay],
        check=True,
        cwd=work,
        text=True,
        input=points,
        stdout=subprocess.PIPE,
        timeout=90,
    ).stdout
    hits = rows(native, "HIT")
    errors = []
    for cell, hit in zip(cells, hits, strict=True):
        expected = cell[-1]
        assert (expected is None) == (hit is None), (cell, hit)
        if hit is not None:
            errors.append(abs(hit - expected))
            assert errors[-1] < 0.002, (cell, hit)
    ref = rows(reference, "POSITION")
    actual = rows(native, "POSITION")
    assert len(ref) == 17
    distances = []
    for r, v in zip(ref, actual, strict=True):
        assert r[0] == v[0] and r[4] == v[4], (r, v)
        distances.append(math.dist(r[1:4], v[1:4]))
        assert distances[-1] < 0.03 and abs(r[2] - v[2]) < 0.002, (r, v)
    # Hold forward against the wall. A grazing hull used to keep the
    # character suspended for the entire run, even after input stopped.
    wall_ref = rows(
        subprocess.run(
            [
                *godot,
                "--fixed-fps",
                "120",
                "--script",
                FIXTURE / "reference.gd",
                "--",
                "--wall",
            ],
            check=True,
            stdout=subprocess.PIPE,
            text=True,
            timeout=90,
        ).stdout,
        "POSITION",
    )
    wall = rows(
        subprocess.run(
            [replay, "--wall"],
            check=True,
            cwd=work,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            timeout=90,
        ).stdout,
        "POSITION",
    )
    assert len(wall) == len(wall_ref) == 30
    for r, v in zip(wall_ref[:13], wall[:13], strict=True):
        assert r[0] == v[0] and r[4] == v[4] and math.dist(r[1:4], v[1:4]) < 0.004, (
            r,
            v,
        )
    # The camera takes different paths around the next corner. Compare
    # the landing platform and floor status after releasing both inputs.
    for r, v in zip(wall_ref[-3:], wall[-3:], strict=True):
        assert (
            r[4] == v[4] == 1
            and math.dist(r[1:3], v[1:3]) < 0.004
            and abs(r[3] - v[3]) < 0.5
        ), (r, v)
    report = dict(
        cells=len(cells),
        hits=len(errors),
        height_error_m=max(errors),
        position_error_m=max(distances),
        module_bytes=len(binary),
    )
    print("GridMap OK", report)
    if output:
        (output / "reference.json").write_text(
            json.dumps(
                dict(
                    **report,
                    godot=ref,
                    app1=actual,
                    wall_godot=wall_ref,
                    wall_app1=wall,
                ),
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Raiz do checkout godot-demo-projects"
    )
    parser.add_argument(
        "--all",
        type=Path,
        help="Gerar também o projeto Godot, Linux, Windows e APK de teste",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.all)
