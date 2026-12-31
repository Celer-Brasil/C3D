"""Compare Platformer 3D's three camera rays against Godot in five scenes."""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_character import build_replay  # noqa: E402
from tests.godot_cubio import platformer_camera  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/ray3d"


def samples(command):
    run = subprocess.run(command, text=True, capture_output=True, timeout=90)
    log = run.stdout + run.stderr
    if run.returncode or "ERROR:" in log or "runtime error:" in log:
        raise RuntimeError(log)
    rows = [json.loads(s[4:]) for s in run.stdout.splitlines() if s.startswith("RAY ")]
    assert len(rows) == 20, rows
    for i, row in enumerate(rows, 1):
        assert len(row) == 5 and row[:2] == [i, i], row
    return rows


def test(work, local, report, s31_replay=None, jolt=False, face_index=False):
    project = work / "lab"
    project.mkdir()
    shutil.copyfile(FIXTURE / "project.godot.in", project / "project.godot")
    for name in ("world.tscn", "world.gd"):
        shutil.copyfile(FIXTURE / name, project / name)
    if jolt:
        settings = project / "project.godot"
        settings.write_text(settings.read_text().replace(
            "[physics]", '[physics]\n3d/physics_engine="Jolt Physics"\n'
            "jolt_physics_3d/queries/enable_ray_cast_face_index=" + str(face_index).lower()
        ))
        script = project / "world.gd"
        if face_index:
            # Force packed colliders and a static compound beyond the single
            # word mask. Toggle a late child while querying the original ones.
            scene = project / "world.tscn"
            with scene.open("a") as output:
                for i in range(64):
                    output.write(
                        f'\n[node name="Pad{i}" type="CollisionShape3D" parent="Surfaces"]\n'
                        f'position = Vector3({60 + i},0,0)\nshape = SubResource("box")\n'
                    )
                output.write('disabled = true\n')
            source = script.read_text().replace("expected_hill := -1", "expected_hill := 0")
            script.write_text(source.replace("\tchecks += 1", """
	face_query.from = Vector3(123, 2, 0)
	face_query.to = Vector3(123, -2, 0)
	var pad_hit := space.intersect_ray(face_query)
	if tick % 2 == 1:
		if not pad_hit.is_empty():
			return
	else:
		if pad_hit.is_empty() or pad_hit.shape != 66:
			return
	$Surfaces/Pad63.disabled = tick % 2 == 0
	checks += 1"""))
        else:
            script.write_text(script.read_text().replace("expected_face := 0", "expected_face := -1"))
    platformer_camera(local, project / "follow_camera.gd")
    ref = samples(
        [
            os.environ.get("GODOT", "godot"),
            "--headless",
            "--fixed-fps",
            "60",
            "--path",
            project,
            "--script",
            FIXTURE / "reference.gd",
        ]
    )
    # Free path, central obstruction, left, right and both sides obstructed.
    assert ref[0][4] == 3 and abs(ref[1][4] - 1.8) < 0.002
    assert ref[2][2] < 15.98 and ref[3][2] > 24.02
    assert ref[4][2:] == [32, 0, 3]
    subprocess.run(
        [
            sys.executable,
            ROOT / "platforms/godot/export.py",
            project,
            "--native-app",
            "--zip",
            work / "lab.zip",
        ],
        env=dict(
            os.environ, C3D_AOT_INSPECT=str(work / "inspect"), C3D_APP_MAX_STEPS="16"
        ),
        check=True,
        timeout=180,
    )
    source = (work / "inspect/app.cpp").read_text()
    # Three camera casts and two inline queries. Named queries remain mutable.
    assert source.count("directRay(") == 5 and "rayParameters(" in source
    actual = samples([build_replay(work, FIXTURE / "replay.cpp")])
    errors = [math.dist(a[2:], b[2:]) for a, b in zip(ref, actual)]
    assert all(e < 0.002 for e in errors), errors
    print(f"Raios OK, desvio máximo da câmera {max(errors) * 1000:.5f} mm")
    if s31_replay:
        from tests.godot_bowling import device_replay

        fields = json.loads((work / "inspect/symbols.json").read_text())["fields"]
        driver = work / "sensor.cpp"
        driver.write_text(
            f"#define FIELD_tick {fields['tick']}\n#define FIELD_checks {fields['checks']}\n"
            + (FIXTURE / "profile.cpp").read_text()
        )
        device_replay(work / "lab.zip", work, s31_replay, 1024, driver=driver,
                      app_name="NRayLab", steps=120)
    if report:
        report.parent.mkdir(exist_ok=True, parents=True)
        report.write_text(
            json.dumps(dict(godot=ref, app1=actual, errors=errors), indent=2)
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Raiz do checkout godot-demo-projects"
    )
    parser.add_argument("--report", type=Path, help="Gravar as amostras em JSON")
    parser.add_argument("--jolt", action="store_true", help="Comparar com Jolt Physics")
    parser.add_argument("--face-index", action="store_true", help="Ativar o índice de faces no Jolt")
    parser.add_argument("--s31-replay", type=Path, help="ZIP de validação automática de 120 passos na placa")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.report, args.s31_replay, args.jolt, args.face_index)
