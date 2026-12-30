"""Compara a sequência de eventos no Godot e no pacote ES5 da mesma cena."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
DRIVER = """
var game=module.exports(data,{}), frame=0;
while (!game.current_scene.done && frame++<120) game.step(1/60,null);
if (!game.current_scene.done) throw Error("timeout: "+JSON.stringify(game.current_scene.trace));
JSON.stringify(game.current_scene.trace);
"""


def runtime(bundle, driver=DRIVER):
    with zipfile.ZipFile(bundle) as z:
        app = z.namelist()[0].split("/")[0]

        def read(name):
            return z.read(app + "/" + name + ".js").decode()

        return (
            "var module={};\n"
            + read("scenes")
            + "\nvar data=module.exports;\n"
            + read("draw")
            + "\nvar render=module.exports;\n"
            + read("tree")
            + "\n"
            + driver
        )


@unittest.skipUnless(shutil.which("godot"), "Godot ausente")
class EventTest(unittest.TestCase):
    def test_same_events(self):
        self.compare("canvas", DRIVER)

    def test_lifecycle(self):
        self.compare("lifecycle", DRIVER)

    def test_grid(self):
        self.compare("grid", DRIVER)

    def test_buttons(self):
        self.compare("buttons", (FIXTURES / "buttons/driver.js").read_text())

    def test_input_map(self):
        self.compare("controls", (FIXTURES / "controls/driver.js").read_text())

    def compare(self, fixture, driver):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(FIXTURES / fixture, project)
            cmd = ["godot", "--headless", "--path", project]
            for action in (["--import"], ["--fixed-fps", "60", "-s", "oracle.gd"]):
                proc = subprocess.run(
                    [*cmd, *action], text=True, timeout=60, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
                )
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertNotIn("ERROR:", proc.stdout)
            expected = json.loads(proc.stdout.split("TRACE ")[1].splitlines()[0])
            bundle = Path(tmp) / "game.zip"
            subprocess.run(
                [
                    sys.executable,
                    ROOT / "platforms/godot/build2d.py",
                    project,
                    "res://main.tscn",
                    "--godot",
                    "godot",
                    "--s31-zip",
                    bundle,
                ],
                check=True,
                timeout=90,
            )
            actual = subprocess.check_output(
                ["node", "-p", "eval(require('fs').readFileSync(0,'utf8'))"],
                input=runtime(bundle, driver),
                text=True,
                timeout=10,
            )
            self.assertEqual(json.loads(actual), expected)
            print("Godot = C3D", actual.strip())


if __name__ == "__main__":
    unittest.main()
