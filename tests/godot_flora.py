"""Integration test using the real addon and only its parameter catalog."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build, flora  # noqa: E402
from modelkit import write_pack  # noqa: E402

ADDON = Path(os.environ.get("GODOT_ADDONS", ROOT.parent / "godot-addons")) / "godot-flora/addons/godot_flora"


@unittest.skipUnless(shutil.which("godot") and (ADDON / "bin/libgodot_flora.so").is_file(),
                     "Requer Godot 4.8 e godot-flora compilado")
class FloraTest(unittest.TestCase):
    def test_recipes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            project = work / "project"
            addon = project / "addons/godot_flora"
            (addon / "templates").mkdir(parents=True)
            for name in ["tree.gd", "library.gd", "flora.gdextension", "bin", "branching.h",
                         "templates/catalog.flora"]:
                (addon / name).symlink_to(ADDON / name)
            for shader in ADDON.glob("*.gdshader*"):
                if shader.suffix != ".uid":
                    (addon / shader.name).symlink_to(shader)
            shutil.copytree(ROOT / "examples/godot/addons/c3d", project / "addons/c3d")
            (project / "project.godot").write_text("config_version=5\n")
            (project / ".godot").mkdir()
            (project / ".godot/extension_list.cfg").write_text("res://addons/godot_flora/flora.gdextension\n")
            cmd = ["godot", "--headless", "--path", project]
            for args in [["--import"], ["-s", ROOT / "tests/flora_extract.gd", "--", work / "trees.json"]]:
                result = subprocess.run(cmd + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=30, text=True)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertNotIn("ERROR:", result.stdout)
            objects = json.loads((work / "trees.json").read_text())
            self.assertEqual(len(objects), 22)
            self.assertTrue(all(o["surfaces"] == [] and "script" not in o for o in objects))
            self.assertEqual(objects[0]["procedure"]["seed"], -178945123)
            self.assertEqual(objects[0]["procedure"]["fields"]["trunk.height"], 8.25)
            self.assertEqual(objects[0]["at"], [-3, -1, 2])
            by_name = {o["path"].split("/")[-1]: o["procedure"] for o in objects}
            self.assertFalse(by_name["dead_tree"]["leaves"])
            self.assertEqual(by_name["pine"]["shape"], "Conical")
            duplicate = dict(objects[0], at=[1, 0, 0], path="copy")
            camera = dict(valid=True, current=True, vertical=True, eye=[-8, 0, 2], forward=[1, 0, 0], fov=65)
            scene = dict(objects=[objects[0], duplicate], cameras=[camera], lights=[])
            app = work / "preview" / "Grove"
            app.mkdir(parents=True)
            for options, expected in (({}, 20.0), ({"budget_ms": 19.0}, 19.0), (False, None)):
                exported = dict(name="Grove", levels=[scene], adaptive=options)
                build.package(exported, app)
                actual = exported["adaptive_config"]
                if expected is None:
                    self.assertIs(actual, False)
                else:
                    self.assertEqual(actual["budget_ms"], expected)
            models, setting, _, _ = build.level(scene, "s", {})
            self.assertEqual(len(models), 1)
            self.assertEqual(len(setting["objects"]), 2)

            trees = {f"{k}_{far}": flora.model(dict(v, far=far), k)
                     for k, v in by_name.items() for far in (False, True)}
            trees["alternate"] = flora.model(dict(by_name["oak"], seed=73), "other")
            path = work / "models.bin"
            index = write_pack(path, trees)
            ram = flora.finish(path, trees, index, work)
            self.assertEqual(ram, 22*(128+64)*27 + 128*27)
            raw = path.read_bytes()
            self.assertEqual(len(raw), 8 + len(trees)*(44+16+flora.RECIPE.size))
            for i in range(len(trees)):
                self.assertEqual(struct.unpack_from("<2I", raw, 12+i*44), (0, 0))
            subprocess.run(["c++", "-std=c++17", "-O2", "-I", work, ROOT / "tests/flora.cpp",
                            "-o", work / "flora"], check=True)
            subprocess.run([work / "flora", path], check=True)


if __name__ == "__main__":
    unittest.main()
