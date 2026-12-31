"""Compare pause, process modes and disabled physics against a fixed-rate Godot run."""

import json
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
        if line.startswith("PAUSE "):
            _, label, data = line.split(maxsplit=2)
            assert label not in rows, result.stdout
            rows[label] = json.loads(data)
    assert not result.returncode and "ERROR:" not in result.stdout, result.stdout
    assert set(rows) == {"paused", "running", "switched", "body0", "body1", "body2"}, result.stdout
    return rows


def compare(work):
    project = work / "project"
    shutil.copytree(ROOT / "tests/fixtures/pause3d", project, ignore=shutil.ignore_patterns(".godot"))
    reference = samples([
        os.getenv("GODOT", "godot"), "--headless", "--path", project, "--fixed-fps", "60",
        "--script", ROOT / "tests/godot_pause_reference.gd",
    ], work)
    subprocess.run([
        sys.executable, ROOT / "platforms/godot/export.py", project,
        "--native-app", "--zip", work / "game.zip",
    ], env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")), check=True)
    binary = build_replay(work, ROOT / "tests/godot_pause.cpp")
    actual = samples([binary], work)
    for label, expected in reference.items():
        assert actual[label] == expected, (label, expected, actual[label])
    print("Godot / APP1 pause OK", *reference)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        compare(Path(tmp))
