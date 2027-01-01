"""Exercise VaelGo's own resources and replay the exported controller on the host."""

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build, gameplay, grade  # noqa: E402

PROJECT = Path(os.environ.get("VAELGO", ROOT.parent / "VaelGo"))


SOURCE = Path(os.environ.get("GODOT_ADDONS", ROOT.parent / "godot-addons"))


def stage(work):
    """Private runtime with the current shared hooks and the game's imported resources."""
    project = work / "project"
    addons = project / "addons"
    cache = project / ".godot"
    addons.mkdir(parents=True)
    cache.mkdir()
    for child in PROJECT.resolve().iterdir():
        if not child.name.startswith(".") and child.name not in (
            "addons",
            "build",
            "export",
        ):
            (project / child.name).symlink_to(child)
    for child in (PROJECT.resolve() / ".godot").iterdir():
        if child.is_file():
            shutil.copyfile(child, cache / child.name)
        elif child.name == "imported":
            (cache / child.name).symlink_to(child)
    for child in (PROJECT.resolve() / "addons").iterdir():
        if child.name in ("godot_flora", "godot_grass", "godot_fence", "godot_fluid", "godot_fauna", "godot_elements"):
            child = (
                SOURCE.resolve() / child.name.replace("_", "-") / "addons" / child.name
            )
        (addons / child.name).symlink_to(child)
    return project


def extract(work, outside=False, river=False, crossing=False):
    project = stage(work) if outside else PROJECT
    target = work / "scene.json"
    result = subprocess.run(
        [
            "godot",
            "--headless",
            "--path",
            project,
            "-s",
            ROOT / ("tests/vael_river.gd" if river else "tests/vael_addons.gd"),
            "--",
            ROOT,
            target,
            *(["crossing" if crossing else "forest"] if outside else []),
        ],
        env=dict(os.environ, XDG_DATA_HOME=str(work / "state")),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=40,
    )
    if result.returncode or "ERROR:" in result.stdout:
        raise AssertionError(result.stdout)
    return json.loads(target.read_text())


def input_steps(app, events):
    build.addon_app.preview(app,build.sdk_path(),None,0)
    proc = subprocess.run([app.parent/"host"], input="".join(build.addon_app.replay(events)),
                          env=dict(os.environ,C3D_TRACE_INPUT="1"), text=True, check=True,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
    return [[-1,*map(int,row.split())] for row in proc.stderr.splitlines()]


def trace():
    return (
        [None] * 8
        + [[120, 215], None]
        + [None] * 20
        + [
            {"dpad": 4},
            {"dpad": 4},
            None,
            {"buttons": 1},
            None,
            {"buttons": 1},
            None,
            [150, 508],
            None,
            {"key": 41, "down": True},
            {"key": 41, "down": False},
        ]
        + [None] * 62
        + [{"key": 40, "down": True}, {"key": 40, "down": False}]
        + [None] * 18
    )


class VaelTest(unittest.TestCase):
    @unittest.skipUnless(
        shutil.which("godot") and (PROJECT / ".godot").is_dir(), "VaelGo importado"
    )
    @unittest.skipUnless((SOURCE / "godot-fluid").is_dir(), "godot-addons")
    def test_river(self):
        import struct

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            scene = extract(work, outside=True, river=True)
            slot = next(
                i
                for i, obj in enumerate(scene["objects"])
                if obj.get("addon") == "fluid"
            )
            river = scene["objects"][slot]
            self.assertEqual(river["at"], [4.5, 4.5, 0])
            motion = river["motion"]
            self.assertTrue(motion["fixed"])
            self.assertGreater(motion["cells"][40][0], 3)
            self.assertLess(motion["cells"][40][1], -2)
            with (work / "scene.json.water").open("rb") as source:
                for cell in motion["cells"]:
                    for actual, value in zip(
                        cell, struct.unpack("<3f", source.read(12)), strict=True
                    ):
                        self.assertAlmostEqual(actual, value, places=5)
                (work / "steps.bin").write_bytes(source.read())
            app = work / "Rio"
            app.mkdir()
            (work / "behaviors.inc").write_text(build.package(scene, app))
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-I",
                    work,
                    f"-DRIVER_GRID=grid{slot}",
                    ROOT / "tests/vael_river.cpp",
                    "-o",
                    work / "test",
                ],
                check=True,
            )
            subprocess.run(
                [work / "test", app / "models.bin", work / "steps.bin"],
                check=True,
                timeout=10,
            )

    def test_grade(self):
        self.assertFalse(any(grade.table([0, 0, 0, 0])))
        self.assertEqual(len(grade.table([0.25, 0.25, 0.25, 0.25])), 4096)
        with self.assertRaises(ValueError):
            grade.table([1, 0, 0, float("nan")])

    def test_dialogue(self):
        with self.assertRaisesRegex(ValueError, "Transição"):
            gameplay.graph(
                dict(cues={"test": "a"}, lines={"a": dict(type="goto", next_id="a")}),
                "test",
                {},
            )
        with self.assertRaisesRegex(ValueError, "c3d_state"):
            gameplay.expand("{{quest_title}}", {})

    @unittest.skipUnless(
        shutil.which("godot") and (PROJECT / ".godot").is_dir(), "VaelGo importado"
    )
    @unittest.skipUnless((SOURCE / "godot-flora").is_dir(), "godot-addons")
    def test_forest(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            scene = extract(work, True)
            objects = scene["objects"]
            self.assertEqual(sum("procedure" in obj for obj in objects), 6)
            self.assertEqual(
                {o["addon"] for o in objects if "addon" in o},
                {"terrain", "grass", "fluid", "rocks", "fence", "fauna"},
            )
            self.assertEqual(
                {o["motion"]["kind"] for o in objects if "motion" in o},
                {"grass", "water", "fauna", "puppet"},
            )
            self.assertEqual(scene["gameplay"]["pickups"][0]["item"], "potion")
            cook = objects[0]
            self.assertEqual(len(cook["bones"]), 16)
            self.assertEqual([clip["name"] for clip in cook["clips"]], ["idle", "talk"])
            self.assertEqual(cook["motion"]["parts"][2]["slot"], 6)
            self.assertEqual(
                len(cook["surfaces"][0]["joints"]), len(cook["surfaces"][0]["points"])
            )
            self.assertEqual(sum("fauna_source" in obj for obj in objects), 1)
            self.assertEqual(len(scene["lights"]), 2)
            self.assertEqual(len(scene["environment"]["elements"]["rows"]), 1441)
            app = work / "Mata"
            app.mkdir()
            (work / "behaviors.inc").write_text(build.package(scene, app))
            joints = cook["surfaces"][0]["joints"]
            self.assertEqual(joints, sorted(joints))
            self.assertGreaterEqual(len(set(joints)), 14)
            self.assertLess(scene["stats"]["triangles"], 4000)
            self.assertLess(scene["stats"]["models_bytes"], 50000)
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-I",
                    work,
                    f"-DBAG=n{len(objects)}v0",
                    ROOT / "tests/vael_forest.cpp",
                    "-o",
                    work / "test",
                ],
                check=True,
            )
            subprocess.run([work / "test", app / "models.bin"], check=True, timeout=10)

    @unittest.skipUnless(
        shutil.which("godot") and (PROJECT / ".godot").is_dir(), "VaelGo importado"
    )
    def test_tavern(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            scene = extract(work)
            data = scene["gameplay"]
            self.assertEqual(scene["cameras"][0]["phantom"]["conversation"]["fov"], 42)
            self.assertEqual(data["players"][0]["tree"]["type"], "BTSelector")
            self.assertNotEqual(*data["icons"][0]["images"])
            self.assertEqual(len(data["grade"]), 4)
            app = work / "Vila"
            app.mkdir()
            (work / "behaviors.inc").write_text(build.package(scene, app))
            self.assertLess(scene["stats"]["triangles"], 2200)
            self.assertLess(scene["stats"]["models_bytes"], 40000)
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-I",
                    work,
                    ROOT / "tests/vael_gameplay.cpp",
                    "-o",
                    work / "test",
                ],
                check=True,
            )
            subprocess.run([work / "test", app / "models.bin"], check=True, timeout=10)
            steps = input_steps(app,trace())
            self.assertEqual(len(steps), len(trace()))
            self.assertEqual(sum(ms & 65535 for _, ms, _ in steps[:30]), 1000)
            self.assertEqual(steps[30][2], 32767 << 16)
            self.assertTrue(steps[33][1] & 131072)
            self.assertEqual(steps[38][1] >> 18, 4)
            self.assertEqual(steps[39][1] >> 18, 7)
            self.assertFalse(steps[39][1] & 131072)


def export_profiles():
    out = ROOT / "build/vael"
    out.mkdir(parents=True, exist_ok=True)
    for outside in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            scene = extract(work, outside)
            replay = work / "trace.json"
            # Collect the vial first, then exercise all three input types.
            steps = ([[116, 265], None] if outside else []) + trace() * 4
            replay.write_text(json.dumps(steps))
            os.environ.update(
                C3D_PROFILE="1",
                C3D_TOUCH_TRACE=str(replay),
                C3D_BENCH="retained",
                C3D_VERIFY_RETAINED="all",
            )
            if outside:
                landscape = copy.deepcopy(scene)
                landscape["name"] = "MataExplorar"
                replay.write_text(json.dumps([None] * 107))
                build.build(landscape, True)
                replay.write_text(json.dumps(steps))
            build.build(copy.deepcopy(scene), True)
            build.build(scene, False, path=out / (scene["name"] + ".zip"))


if __name__ == "__main__":
    if sys.argv[1:] == ["--export"]:
        export_profiles()
    else:
        unittest.main()
