"""Differential test against VaelGo's installed Noetic extension."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from godot_vael import PROJECT, ROOT, build, stage


def capture(work):
    project = stage(work)
    for game, args in [
        (PROJECT, [work / "reference.bin"]),
        (PROJECT, [work / "travel.bin"]),
        (project, [work / "scene.json", ROOT]),
    ]:
        result = subprocess.run(
            [
                "godot",
                "--headless",
                "--path",
                game,
                "-s",
                ROOT / "tests/vael_fauna.gd",
                "--",
                *args,
            ],
            env=dict(os.environ, XDG_DATA_HOME=str(work / "state")),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=90,
        )
        if result.returncode or "ERROR:" in result.stdout:
            raise AssertionError(result.stdout)
    scene = json.loads((work / "scene.json").read_text())
    agents = [
        (i, o["motion"])
        for i, o in enumerate(scene["objects"])
        if o.get("addon") == "fauna"
    ]
    species = json.loads((PROJECT / "data/content/wildlife.json").read_text())[
        "species"
    ]
    assert {m["definition"]["species"] for _, m in agents} == {
        sp["id"] for sp in species
    }
    assert len(agents) == 12 and len(agents[0][1]["sites"]) == 5
    return scene, [i for i, _ in agents]


def run(work, export):
    scene, slots = capture(work)
    if export:
        replay = work / "trace.json"
        replay.write_text(json.dumps([None] * 360))
        os.environ.update(
            C3D_PROFILE="1",
            C3D_TOUCH_TRACE=str(replay),
            C3D_BENCH="retained",
            C3D_VERIFY_RETAINED="all",
        )
        out = ROOT / "build/fauna"
        out.mkdir(parents=True, exist_ok=True)
        build.build(copy.deepcopy(scene), True)
        build.build(scene, False, path=out / "Fauna.zip")
        return
    app = work / "Fauna"
    app.mkdir(exist_ok=True)
    (work / "behaviors.inc").write_text(build.package(scene, app))
    assert scene["stats"]["triangles"] <= 4000
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O2",
            "-I",
            work,
            "-DWILDLIFE_SLOTS=" + ",".join(map(str, slots)),
            ROOT / "tests/vael_fauna.cpp",
            "-o",
            work / "check",
        ],
        check=True,
    )
    for trace in ("reference.bin", "travel.bin"):
        subprocess.run(
            [work / "check", app / "models.bin", work / trace],
            check=True,
            timeout=10,
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), sys.argv[1:] == ["--export"])
