"""Compare native SpringArm3D sweeps and child transforms against Godot."""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.godot_character import ROOT, build_replay


def samples(command, work):
    result = subprocess.run(command, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, timeout=60)
    rows = {}
    for line in result.stdout.splitlines():
        if line.startswith("ARM "):
            _, index, data = line.split(maxsplit=2)
            label = int(index)
            assert label not in rows, result.stdout
            row = json.loads(data)
            assert len(row) == 10 and all(map(math.isfinite, row)), line
            rows[label] = row
    assert not result.returncode and "ERROR:" not in result.stdout, result.stdout
    assert "runtime error:" not in result.stdout, result.stdout
    assert set(rows) == set(range(11)), result.stdout
    return rows


def compare(work):
    project = work / "project"
    shutil.copytree(ROOT / "tests/fixtures/arm3d", project, ignore=shutil.ignore_patterns(".godot"))
    reference = samples([
        os.getenv("GODOT", "godot"), "--headless", "--path", project, "--fixed-fps", "60",
        "--script", ROOT / "tests/godot_arm_reference.gd", "--quit-after", "150",
    ], work)
    subprocess.run([
        sys.executable, ROOT / "platforms/godot/export.py", project,
        "--native-app", "--zip", work / "game.zip",
    ], env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")), check=True)
    binary = build_replay(work, ROOT / "tests/godot_arm.cpp")
    actual = samples([binary], work)
    # A wide lens sees the edge. Excluding both blockers restores full travel.
    assert reference[0][0] + 1 < reference[1][0]
    assert reference[9][0] == 5 and reference[10][0] == reference[0][0]
    maximum = 0
    for label, expected in reference.items():
        for field, (a, b) in enumerate(zip(expected, actual[label])):
            maximum = max(maximum, abs(a - b))
            assert abs(a - b) <= 0.001, (label, field, a, b)
    print(f"Godot / APP1 SpringArm3D OK, {len(reference)} states, max error {maximum:.8f}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        compare(Path(tmp))
