"""Replay the official RigidBody Character 3D scene with native dynamic instances."""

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
from tests.godot_cubio import TOUCH, copy_project  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/rigid_character"
APP = "NRigidBodyCharacter3D"


def replay(cmd):
    run = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=120)
    if (
        "ERROR:" in run.stderr
        or "runtime error:" in run.stderr
        or "SCRIPT ERROR" in run.stdout
    ):
        raise ValueError(run.stderr + run.stdout)
    rows = [
        json.loads(line[6:])
        for line in run.stdout.splitlines()
        if line.startswith("RIGID ")
    ]
    assert len(rows) == 13 and all(len(row) == 7 for row in rows), rows
    return rows, run.stdout


def test(work, local, output, scale=4):
    project = work / "rigid"
    copy_project(local, project, FIXTURE)
    godot = [os.environ.get("GODOT", "godot"), "--headless", "--path", project]
    subprocess.run([*godot, "--import"], check=True, timeout=90)
    ref, _ = replay(
        [*godot, "--fixed-fps", "120", "--script", FIXTURE / "reference.gd"]
    )
    bundle = (output or work) / "rigid.zip"
    targets = (
        ["--all", output, "--android-renderer", "mobile"]
        if output
        else ["--zip", bundle]
    )
    env = dict(
        os.environ,
        C3D_AOT_INSPECT=str(work / "inspect"),
        C3D_APP_INSTANCES="16",
        C3D_APP_RECYCLE="1",
        C3D_APP_DESPAWN_Y="-10",
        C3D_APP_SCALE=str(scale),
        C3D_APP_BULLET_KIB="640",
        C3D_APP_OPT="3",
        C3D_PROFILE="1",
        C3D_APP_MAX_STEPS="18",
    )
    subprocess.run(
        [
            sys.executable,
            ROOT / "platforms/godot/export.py",
            project,
            "--native-app",
            "--touch",
            TOUCH,
            *targets,
        ],
        check=True,
        env=env,
        timeout=360,
    )
    with zipfile.ZipFile(bundle) as z:
        assert not z.testzip()
        assert json.loads(z.read(APP + "/app.json"))["main"] == "main.clrn"
        header = z.read(APP + "/main.clrn")[:128]
        assert header[112:116] == b"APP1"
        jobs = os.environ.get("C3D_APP_JOBS", "1") == "1"
        assert header[124:] == (b"JOB1" if jobs else bytes(4))
        assert not any(n.endswith(".js") for n in z.namelist())
    binary = build_replay(work, FIXTURE / "replay.cpp")
    report = {"godot": ref}
    for stride in (1, 12):
        rows, stdout = replay([binary, str(stride)])
        if stride == 12:
            images = [line for line in stdout.splitlines() if line.startswith("FRAME ")]
            for mode in ("full", "jobs"):
                other, log = replay([binary, "12", mode, str(scale)])
                reference = [
                    line for line in log.splitlines() if line.startswith("FRAME ")
                ]
                assert other == rows and len(images) == len(reference) == 801
                for image, expected in zip(images, reference):
                    assert image == expected, (mode, image, expected)
                if mode == "jobs":
                    status = next(line for line in log.splitlines() if line.startswith("JOBS "))
                    assert status.startswith(("JOBS requests=", "JOBS unavailable (legacy APP1 SDK)"))
                    print(status)
            print(stdout.splitlines()[-2], "801 frames OK")
        errors = []
        for expected, row in zip(ref, rows):
            assert expected[0] == row[0] and expected[5:] == row[5:], (expected, row)
            errors.append(
                [math.dist(expected[1:4], row[1:4]), abs(expected[4] - row[4])]
            )
        assert (
            ref[5][2] > 3.4
            and ref[-1][6] == 2
            and all(max(pair) < 0.01 for pair in errors)
        ), errors
        print(stdout.splitlines()[-1])
        print(
            "RIGID OK",
            120 // stride,
            "FPS, desvios máximos (m, m/s)",
            list(map(max, zip(*errors))),
        )
        report[str(stride)] = dict(
            app1=rows, errors=errors, instances=stdout.splitlines()[-1]
        )
    if output:
        (output / "reference.json").write_text(json.dumps(report, indent=2))
        shutil.copy2(project / "LICENSE.md", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Raiz do checkout godot-demo-projects"
    )
    parser.add_argument(
        "--all", type=Path, help="Também exportar Linux, Windows e Android"
    )
    parser.add_argument("--scale", type=int, choices=(2, 4), default=4)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        test(Path(temp), args.local, args.all, args.scale)
