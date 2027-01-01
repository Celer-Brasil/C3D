"""Compara a sequência de eventos no Godot e na referência Node da mesma cena."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
DRIVER = """
var game=module.exports(data,{}), frame=0;
while (!game.current_scene.done && frame++<120) game.step(1/60,null);
if (!game.current_scene.done) throw Error("timeout: "+JSON.stringify(game.current_scene.trace));
JSON.stringify(game.current_scene.trace);
"""


sys.path.insert(0, str(ROOT))
from tests import es5_reference


def runtime(project, driver):
    canvas = project.parent / "canvas.json"
    subprocess.run(["godot", "--headless", "--path", project, "-s",
                    ROOT / "platforms/godot/scene2d.gd", "--", "res://main.tscn", canvas],
                   check=True, timeout=90)
    modules = {}

    def capture(app, *_):
        for name in ("scenes", "draw", "tree"):
            modules[name] = (app / (name + ".js")).read_text()

    with patch.object(es5_reference, "preview", capture):
        es5_reference.build(json.loads(canvas.read_text()), None)
    return ("var module={};\n" + modules["scenes"] + "\nvar data=module.exports;\n"
            + modules["draw"] + "\nvar render=module.exports;\n" + modules["tree"] + "\n" + driver)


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
            actual = subprocess.check_output(
                ["node", "-p", "eval(require('fs').readFileSync(0,'utf8'))"],
                input=runtime(project, driver),
                text=True,
                timeout=10,
            )
            self.assertEqual(json.loads(actual), expected)
            print("Godot = C3D", actual.strip())


if __name__ == "__main__":
    unittest.main()
