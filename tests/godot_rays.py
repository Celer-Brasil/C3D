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


def test(work, local, report, s31_replay=None):
    project = work / "lab"
    project.mkdir()
    shutil.copyfile(FIXTURE / "project.godot.in", project / "project.godot")
    for name in ("world.tscn", "world.gd"):
        shutil.copyfile(FIXTURE / name, project / name)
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
    parser.add_argument("--s31-replay", type=Path, help="ZIP de validação automática de 120 passos na placa")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.report, args.s31_replay)
