"""Replay the installed VaelGo LimboAI trees against their exported decisions."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from godot_vael import input_steps, ROOT, PROJECT, build, gameplay


def godot(work, script, kinds):
    result = subprocess.run(
        [
            "godot",
            "--headless",
            "--path",
            PROJECT,
            "-s",
            ROOT / f"tests/limbo_{script}.gd",
            "--",
            ROOT,
            work,
            *kinds,
        ],
        env=dict(os.environ, XDG_DATA_HOME=str(work / "state")),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
    )
    if result.returncode or "ERROR:" in result.stdout or "leaked" in result.stdout:
        raise AssertionError(result.stdout[-2000:])


def replay(work, kinds):
    godot(work, "scene", kinds)
    godot(work, "reference", kinds)
    scene = json.loads((work / "arena.json").read_text())
    assert [a["kind"] for a in scene["gameplay"]["enemies"]] == kinds
    app = work / "Arena"
    app.mkdir(exist_ok=True)
    hero = gameplay.slot_of(scene["objects"], scene["gameplay"]["hero"]["path"])
    rig = scene["objects"][hero]
    assert len(rig["bones"]) == 16 and rig["motion"]["role"] == "hero"
    assert [clip["name"] for clip in rig["clips"]] == [
        "idle",
        "run",
        "attack",
        "hit",
        "swordblock",
        "roll",
        "jump",
        "crouchidle",
        "swordheavy",
    ]
    flags = [f"-DHERO_BODY=puppet{hero}"]
    for i, e in enumerate(scene["gameplay"]["enemies"]):
        slot = gameplay.slot_of(scene["objects"], e["path"])
        obj = scene["objects"][slot]
        if e["stats"]["model"] in ("monsters/sand_worm", "fauna/wolf"):
            assert "bones" not in obj
            continue
        assert len(obj["bones"]) == 16 and len(obj["motion"]["parts"]) == 16
        if e["kind"] == "witch":
            assert obj["motion"]["spells"] == ["thornmirror", "briarloop"]
            flags += [f"-DWITCH={i}", f"-DCASTER={slot}"]
    (work / "behaviors.inc").write_text(build.package(scene, app))
    assert scene["stats"]["models_bytes"] < 128 * 1024
    assert scene["stats"]["triangles"] < 4000
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O2",
            f"-DHERO={hero}",
            *flags,
            "-I",
            work,
            ROOT / "tests/limbo.cpp",
            "-o",
            work / "test",
        ],
        check=True,
    )
    trace = work / "controls.json"
    trace.write_text(
        json.dumps(
            [
                [230, 550],
                None,
                {"buttons": 4},
                None,
                {"key": 21, "down": True},
                {"key": 21, "down": False},
                [640, 550],
                None,
                [772, 550],
                None,
                [30, 260],
                None,
            ]
        )
    )
    steps = [ms for _,ms,_ in input_steps(app,json.loads(trace.read_text()))]
    assert [ms >> 21 for ms in steps] == [1, 0, 2, 0, 4, 0, 8, 0, 16, 0, 0, 0], steps
    assert [i for i, ms in enumerate(steps) if ms & 65536] == [11]
    return subprocess.run([work / "test", app / "models.bin", work / "reference.txt"], timeout=20).returncode


def export(work):
    target = ROOT / "build/limbo"
    target.mkdir(parents=True, exist_ok=True)
    godot(work, "scene", ["goblin", "goblin-brute"])
    scene = json.loads((work / "arena.json").read_text())
    replay = work / "trace.json"
    os.environ.update(
        C3D_PROFILE="1", C3D_TOUCH_TRACE=str(replay), C3D_BENCH="retained", C3D_VERIFY_RETAINED="all"
    )
    trace = (
        [None] * 24
        + [[230, 551], None, {"buttons": 4}, None, {"key": 21, "down": True}, {"key": 21, "down": False}]
        + [None] * 12
    )
    trace += [{"buttons": 1}, None] + [{"dpad": 8}] * 6 + [[772, 550], None] + [None] * 19
    trace += [{"dpad": 2}] * 6 + [[650, 550]] * 13 + [None] * 30
    replay.write_text(json.dumps(trace * 3))
    test = copy.deepcopy(scene)
    test["name"] = "ArenaReplay"
    build.build(test, True)
    replay.write_text(json.dumps([None] * 27))
    build.build(copy.deepcopy(scene), True)
    build.build(scene, False, path=target / "Arena.zip")
    godot(work, "scene", ["witch"])
    scene = json.loads((work / "arena.json").read_text())
    scene["name"] = "Ritos"
    replay.write_text(json.dumps([None] * 48))
    build.build(copy.deepcopy(scene), True)
    test = copy.deepcopy(scene)
    test["name"] = "RitosReplay"
    replay.write_text(json.dumps([None] * 48 + [[230, 550], None] + [None] * 150))
    build.build(test, True)
    build.build(scene, False, path=target / "Ritos.zip")


def main():
    kinds = sorted(p.stem for p in (PROJECT / "game/creatures/enemies").glob("*.tres"))
    assert kinds
    errors = 0
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if sys.argv[1:] == ["--export"]:
            export(work)
            return 0
        for i in range(0, len(kinds), 5):
            errors += replay(work, kinds[i : i + 5])
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
