"""Replay the authored terrace gate and the player without a combat target."""

import json
import os
from pathlib import Path
import subprocess
import tempfile

from godot_vael import ROOT, stage, build, gameplay


def capture(work):
    project = stage(work)
    target = work / "scene.json"
    run = subprocess.run(
        ["godot", "--headless", "--path", project, "-s", ROOT / "tests/vael_gate.gd", "--", ROOT, target],
        env=dict(os.environ, XDG_DATA_HOME=str(work / "data")),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=45,
    )
    assert not run.returncode and "ERROR:" not in run.stdout, run.stdout
    return json.loads(target.read_text())


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        scene = capture(work)
        objects = scene["objects"]
        hero = gameplay.slot_of(objects, scene["gameplay"]["hero"]["path"])
        (gate,) = [i for i, o in enumerate(objects) if o.get("motion", {}).get("kind") == "gate"]
        app = work / "Socalco"
        app.mkdir()
        assert not scene["gameplay"].get("enemies")
        (work / "behaviors.inc").write_text(build.package(scene, app))
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O2",
                "-I",
                work,
                "-I",
                build.sdk_path() / "tools/native/common",
                f"-DHERO={hero}",
                f"-DGATE=gate{gate}",
                f"-DLEAF={gate}",
                f"-DWALLS={len(scene['solids'])}",
                ROOT / "tests/vael_gate.cpp",
                "-o",
                work / "gate",
            ],
            check=True,
        )
        with (work / "scene.json.angles").open() as angles:
            subprocess.run([work / "gate"], stdin=angles, check=True, timeout=30)


if __name__ == "__main__":
    main()
