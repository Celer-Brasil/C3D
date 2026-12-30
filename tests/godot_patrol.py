"""Exercise Platformer 3D's original rigid enemies in the native runtime."""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_platformer import prepare as base, FIXTURE as ACTOR  # noqa: E402
from tests.godot_cubio import copy_project, checked_blob  # noqa: E402

from tests.godot_character import build_replay  # noqa: E402
from tests.godot_gridmap import rows  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/platformer_patrol"


def prepare(work, local, attack=False, *, original_shots=False):
    project = base(work, local, original_shots=original_shots)
    copy_project(local, project, FIXTURE)
    lock = json.loads((ACTOR / "files.json").read_text())

    def original(name):
        path = lock["prefix"] + name
        return checked_blob(local, lock["revision"], path, lock["files"][path]).decode()

    source = original("game.tscn")
    if attack:
        # Exercise the real nested Label3D counter on the attack route.
        path = project / "player/player.tscn"
        player = original("player/player.tscn")
        path.write_text(
            player[: player.index('[node name="BlobShadow"')]
            + '\n[editable path="Player"]\n'
        )
    stage = project / "game.tscn"
    enemy = next(s for s in source.splitlines() if 'path="res://enemy/enemy.tscn"' in s)
    enemy += (
        "\n"
        + source[
            source.index('[sub_resource type="PhysicsMaterial"') : source.index(
                '[node name="Game"'
            )
        ]
    )
    nodes = source[source.index('[node name="Enemies"') :].split(
        '\n[node name="Player"', 1
    )[0]
    if attack:
        nodes = nodes.replace("18.3062, 5.40827, 5.96938", "10.0, 2.15, 15.45")
    stage.write_text(
        stage.read_text().replace('[node name="Game"', enemy + '\n\n[node name="Game"')
        + "\n"
        + nodes
    )
    name = "Sentinel" if attack else "Patrol"
    g = project / "project.godot"
    g.write_text(g.read_text().replace('config/name="Pilot"', f'config/name="{name}"'))
    profile = project / "c3d.export.json"
    settings = json.loads(profile.read_text())
    settings.update(nodes=124, bullet_kib=1312)
    profile.write_text(json.dumps(settings, indent=2) + "\n")
    return project.rename(work / name.lower())


def compare(reference, native, attack):
    centers, actual_centers = [rows(s, "CENTER") for s in (reference, native)]
    assert len(centers) == len(actual_centers) == (1 if attack else 3)
    for expected, observed in zip(centers, actual_centers):
        assert math.dist(expected, observed) < 0.00002, (expected, observed)
    if not attack:
        assert math.dist(centers[0], centers[1]) > 0.001
        assert math.dist(centers[0], centers[2]) < 0.00002
    ref, actual = [rows(s, "TRACE") for s in (reference, native)]
    for i, (a, b) in enumerate(zip(ref, actual)):
        assert len(a) == len(b) == 12 and a[0] == b[0] == i * 5
        assert all(math.isfinite(x) for x in a[1:8] + b[1:8])
    if not attack:
        expected, observed = [rows(s, "PATROL") for s in (reference, native)]
        assert len(expected) == len(observed) == len(actual) == len(ref) == 101
        for a, b in zip(expected, observed):
            assert len(a) == len(b) == 13 and a[0] == b[0]
        errors = []
        for j in range(1, 13, 3):
            trace = [
                math.dist(a[j : j + 3], b[j : j + 3])
                for a, b in zip(expected, observed)
            ]
            assert trace[0] < 0.001
            assert (
                math.dist(observed[0][j : j + 3 : 2], observed[-1][j : j + 3 : 2]) > 0.5
            )
            errors.append(max(trace))
        # Nonlinear edge turns amplify small contact differences. Keep
        # individual tolerances and the complete trajectories in the report.
        assert all(err < limit for err, limit in zip(errors, [0.025, 0.35, 1, 1.3])), (
            errors
        )
        assert all(r[8:] == ["walk", 1, 1, 1] for r in actual)
        assert actual[40][7] > 2 and actual[-1][7] < -2
        return dict(max_error_m=errors, centers=actual_centers, godot=expected, app1=observed)

    def events(samples, stdout):
        assert samples[0][8:] == ["walk", 1, 1, 1]
        impact = next(r for r in samples if r[8] == "impact")
        assert impact[9:] == [0, 0, 1]
        explosion = next(r for r in samples if r[8] == "extra/explode")
        hidden = next(r for r in samples if not r[11])
        freed = int(re.search(r"^FREED (\d+)$", stdout, re.M)[1])
        assert 50 < impact[0] < explosion[0] <= hidden[0] < freed == samples[-1][0] + 5
        return [impact[0], explosion[0], hidden[0], freed]

    a, b = events(ref, reference), events(actual, native)
    assert all(abs(x - y) <= 5 for x, y in zip(a, b)), (a, b)
    delta = [math.dist(x[1:4], y[1:4]) for x, y in zip(ref, actual)]
    before = max(delta[: min(a[0], b[0]) // 5])
    assert before < 0.03, before
    assert max(delta) < 5.3, max(delta)
    return dict(
        events_godot=a,
        events_app1=b,
        before_m=before,
        max_error_m=max(delta),
        godot=ref,
        app1=actual,
    )


def save_frame(path):
    """Convert the unmodified APP1 frame from big-endian RGB565."""
    raw = np.fromfile(path, dtype=">u2").reshape(600, 1024)
    channels = (
        (raw >> 11) * 255 // 31,
        ((raw >> 5) & 63) * 255 // 63,
        (raw & 31) * 255 // 31,
    )
    Image.fromarray(np.stack(channels, axis=-1).astype("uint8")).save(
        path.with_suffix(".png")
    )


def test(work, local, output, attack):
    project = prepare(work, local, attack)
    name = project.name
    if output:
        output.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(
            output / f"{name}-godot.zip", "w", zipfile.ZIP_DEFLATED
        ) as z:
            for p in sorted(project.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(project))
        shutil.copyfile(project / "LICENSE.md", output / "LICENSE.md")
    godot = [os.getenv("GODOT", "godot"), "--headless", "--path", project]
    subprocess.run([*godot, "--import"], check=True, timeout=100)
    flag = ["--attack"] if attack else []
    ref = subprocess.run(
        [
            *godot,
            "--fixed-fps",
            "120",
            "--script",
            FIXTURE / "reference.gd",
            "--",
            *flag,
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert "ERROR:" not in ref.stderr, ref.stderr
    bundle = (output or work) / f"{name}.zip"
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
        timeout=480,
        env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")),
    )
    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None and not any(n.endswith(".js") for n in z.namelist())
        prefix = "N" + name.title() + "/"
        assert json.loads(z.read(prefix + "app.json"))["main"] == "main.clrn"
        binary = z.read(prefix + "main.clrn")
        assert binary[:4] == b"CLRN" and binary[112:116] == b"APP1"
    replay = build_replay(work, FIXTURE / "replay.cpp")
    result = subprocess.run(
        [replay, *flag],
        cwd=work,
        text=True,
        capture_output=True,
        check=True,
        timeout=90,
    )
    assert "runtime error:" not in result.stderr, result.stderr
    report = compare(ref.stdout, result.stdout, attack)
    report["module_bytes"] = len(binary)
    report["sha256"] = hashlib.sha256(binary).hexdigest()
    print(name, "OK", {k: v for k, v in report.items() if k not in ("godot", "app1")})
    if output:
        (output / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
        for frame in work.glob("*.raw"):
            target = output / f"{name}-{frame.name}"
            shutil.copyfile(frame, target)
            save_frame(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Raiz do checkout godot-demo-projects"
    )
    parser.add_argument(
        "--all", type=Path, help="Gerar projeto editável, Linux, Windows, APK e S31"
    )
    parser.add_argument("--route", choices=["patrol", "attack", "both"], default="both")
    args = parser.parse_args()
    for attack in (False, True):
        if args.route in ("both", "attack" if attack else "patrol"):
            with tempfile.TemporaryDirectory() as tmp:
                test(Path(tmp), args.local, args.all, attack)
