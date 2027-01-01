"""Integration with the shared Godot addons. No device or VaelGo installation changes."""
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
from platforms.godot import build  # noqa: E402

SOURCE = Path(os.environ.get("GODOT_ADDONS", ROOT.parent / "godot-addons"))
NAMES = "flora fence fluid elements grass fauna puppet rocks".split()


def prepare(project):
    project.mkdir()
    (project / "project.godot").write_text('''config_version=5
[application]
config/name="Bioma"
run/main_scene="res://bioma.tscn"
[rendering]
renderer/rendering_method="gl_compatibility"
[physics]
common/physics_ticks_per_second=30
''')
    (project / "bioma.tscn").write_text('[gd_scene format=3]\n[node name="Bioma" type="Node3D"]\n')
    addons = project / "addons"
    for name in NAMES:
        folder = "godot_" + name
        source = SOURCE / ("godot-" + name) / "addons" / folder
        # Rock3D.generate_mesh currently uses GDScript. Do not load an
        # unfinished optional native library in the isolated test.
        ignore = ["*.dll", "android", "windows"]
        if name == "rocks" and not (source / "bin/libgodot_rocks.so").exists():
            ignore.append("*.gdextension")
        shutil.copytree(source, addons / folder, ignore=shutil.ignore_patterns(*ignore))
    shutil.copytree(ROOT / "examples/godot/addons/c3d", addons / "c3d")
    shutil.copytree(SOURCE / "world_tools", addons / "world_tools")
    shutil.copyfile(SOURCE / "godot-fauna/kernel/assets/rabbit.noetic.ron", project / "rabbit.noetic.ron")
    forest = ROOT.parent / "VaelGo/data/flora.json"
    if forest.exists():
        (project / "data").mkdir()
        shutil.copyfile(forest, project / "data/flora.json")
    (project / ".godot").mkdir()
    (project / ".godot/extension_list.cfg").write_text("".join(
        f"res://{p.relative_to(project)}\n" for p in sorted(addons.glob("*/*.gdextension"))))


@unittest.skipUnless(shutil.which("godot") and (SOURCE / "godot-flora").is_dir(), "Godot e godot-addons")
class AddonsTest(unittest.TestCase):
    def test_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            project = work / "game"
            prepare(project)
            cmd = ["godot","--headless","--path",project]
            for args in [["--import"], ["-s",ROOT/"tests/addons_scene.gd","--",work/"scene.json"]]:
                result = subprocess.run(cmd + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=60, text=True)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertNotIn("ERROR:", result.stdout)
            scene = json.loads((work/"scene.json").read_text())
            objects = scene["objects"]
            self.assertEqual(len(scene["lights"]), 2)
            self.assertEqual(len(scene["environment"]["elements"]["rows"]), 1441)
            self.assertEqual(sum("procedure" in o for o in objects), 1)
            self.assertEqual({o["addon"] for o in objects if "addon" in o},
                             {"fence","rocks","grass","fauna","fluid"})
            motions = {o["motion"]["kind"]: i for i,o in enumerate(objects) if "motion" in o}
            self.assertEqual(set(motions), {"puppet","grass","water","fauna"})
            app = work/"Bioma"
            app.mkdir()
            script = build.package(scene, app)
            (work/"behaviors.inc").write_text(script)
            self.assertFalse(list(app.glob("*.js")))
            self.assertEqual(json.loads((app/"app.json").read_text())["main"], "main.clrn")
            self.assertLess(scene["stats"]["triangles"], 1500)
            self.assertLess(scene["stats"]["models_bytes"], 32000)
            subprocess.run(["c++","-std=c++17","-O2","-I",work,
                            *(f"-D{k.upper()}_SLOT={i}" for k,i in motions.items()),
                            ROOT/"tests/biome.cpp","-o",work/"test"], check=True)
            subprocess.run([work/"test",app/"models.bin",work/"scene.json.water"],check=True,timeout=10)
            result = subprocess.run(cmd + ["-s", ROOT/"tests/grass_reference.gd", "--", work/"tracks"],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("ERROR:", result.stdout)
            tracks = json.loads((work/"tracks.json").read_text())
            field, = [i for i,o in enumerate(tracks["objects"]) if o.get("addon") == "grass"]
            feet = [i for i,o in enumerate(tracks["objects"]) if "trample" in o]
            self.assertEqual(len(feet), 2)
            target = work/"Footprints"
            target.mkdir()
            (work/"behaviors.inc").write_text(build.package(tracks,target))
            subprocess.run(["c++","-std=c++17","-O2","-I",work,f"-DFIELD={field}",
                            f"-DLEFT_FOOT={feet[0]}",f"-DRIGHT_FOOT={feet[1]}",
                            ROOT/"tests/grass_tracks.cpp","-o",work/"tracks_test"],check=True)
            subprocess.run([work/"tracks_test",target/"models.bin",work/"tracks.bin"],check=True,timeout=10)


if __name__ == "__main__":
    unittest.main()
