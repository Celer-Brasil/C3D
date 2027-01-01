"""Exercise the public export CLI with no APP1 opt-in and with stale settings."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class NativeExport(unittest.TestCase):
    def test_only_native_packages_reach_the_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "game.zip"
            env = dict(os.environ, C3D_NATIVE_APP="0", C3D_PHYSICS_2D="script")
            env.pop("C3D_AOT_INSPECT", None)

            def export(fixture, *flags):
                return subprocess.run([
                    sys.executable, ROOT / "platforms/godot/export.py", ROOT / "tests/fixtures" / fixture,
                    "--zip", target, *flags,
                ], text=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)

            result = export("buttons", "--options-json", '{"version":1,"runtime":"physics2d"}')
            self.assertEqual(result.returncode, 0, result.stdout)
            with zipfile.ZipFile(target) as archive:
                files = {Path(name).name: archive.read(name) for name in archive.namelist()}
                self.assertEqual(json.loads(files["app.json"])["main"], "main.clrn")
                self.assertEqual(files["main.clrn"][:4], b"CLRN")
                self.assertEqual(files["main.clrn"][112:116], b"APP1")
                self.assertFalse(any(p.endswith((".js", ".gd", ".gdc")) for p in files))
            previous = target.read_bytes()
            for fixture, flags, message in [
                ("buttons", ["--physics-2d", "script"], "--physics-2d"),
                ("buttons", ["--gdnc", str(Path(temp) / "missing")], "GDNC"),
                ("rigid2d", [], "Box2D"),
            ]:
                with self.subTest(fixture=fixture, flags=flags):
                    result = export(fixture, *flags)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn(message, result.stdout)
                    self.assertEqual(target.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
