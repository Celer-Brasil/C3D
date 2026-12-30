"""Exercise fixed light conversion, falloff, shadow depth and visibility."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.aot import panels  # noqa: E402
from platforms.godot.aot.lights import compile_lights, tone_curve  # noqa: E402


def scene():
    spot = dict(
        type="spot",
        at=[0, 0, 2],
        direction=[0, 0, -1],
        color=0xFF0000,
        power=1,
        range=4,
        outer=45,
        attenuation=1,
        angle_attenuation=1,
        shadow=True,
    )
    omni = dict(spot, type="point", range=1, shadow=False)
    sun = dict(spot, type="directional", direction=[0, -1, 0], shadow=False)
    mesh = dict(
        rigid=True, cast_shadow=True, surfaces=[dict(points=[[-0.25] * 3, [0.25] * 3])]
    )
    return dict(
        lights=[spot, omni, sun], objects=[mesh], environment=dict(exposure=1.44)
    )


@patch.dict(os.environ, C3D_APP_LIGHTS="1")
class LightTest(unittest.TestCase):
    def test_native(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            level = scene()
            level["lights"][0]["angle_attenuation"] = 0.5
            level["environment"].update(tonemap="filmic", white=1.0)
            level["objects"][0]["gloss"] = [0.5, 0.5]
            code = compile_lights(level)
            self.assertIn("C3D_EXPOSURE 1.20000000e+00f", code)
            (root / "model.inc").write_text(code)
            exe = root / "native"
            subprocess.run(
                [
                    "g++",
                    "-std=c++17",
                    "-O1",
                    "-I",
                    root,
                    "-Wall",
                    "-Wextra",
                    "-fsanitize=undefined,address",
                    "-fno-sanitize-recover=all",
                    "-no-pie",
                    Path(__file__).with_suffix(".cpp"),
                    "-o",
                    exe,
                ],
                check=True,
            )
            subprocess.run([exe], check=True)

    def test_tone(self):
        for mode in ("filmic", "reinhard"):
            for white in (1, 2):
                lut = tone_curve(mode, white)
                self.assertEqual(len(lut), 1024)
                self.assertEqual(lut, sorted(lut))
                self.assertEqual((lut[0], lut[-1]), (0, 247))
                self.assertLess(lut[64], lut[128])
            self.assertGreater(tone_curve(mode, 1)[150], tone_curve(mode, 2)[150])
        for white in (0, -1, float("inf")):
            with self.assertRaises(ValueError):
                tone_curve("filmic", white)

    def test_panel_grid(self):
        import numpy as np

        quad = dict(
            points=[[0, 0, 0], [8, 0, 0], [0, 3, 0], [8, 3, 0]],
            indices=[0, 1, 2, 3, 2, 1],
            glow=False,
        )
        obj = dict(at=[0, 0, 0], surfaces=[quad])
        lights = scene()["lights"][:1]
        for excluded in (
            dict(obj, rigid=True),
            dict(obj, at=[0, 0, 3]),
            dict(obj, surfaces=[dict(quad, texture=1)]),
            dict(obj, surfaces=[dict(quad, glow=True)]),
        ):
            self.assertEqual(panels.refine([excluded], lights, 5000), 0)
        self.assertEqual(panels.refine([obj], lights, 2), 0)
        count = panels.refine([obj], lights, 5000)
        self.assertGreater(count, 0)
        self.assertEqual(len(quad["indices"]), (2 + count) * 3)
        tri = np.asarray(quad["points"])[np.array(quad["indices"]).reshape(-1, 3)]
        normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        self.assertTrue((normals[:, 2] > 0).all())
        self.assertAlmostEqual(normals[:, 2].sum() / 2, 24)
        self.assertTrue((np.ptp(tri, axis=1)[:, 0] < 8).all())

    def test_disabled(self):
        data = scene()
        with patch.dict(os.environ, C3D_APP_LIGHTS="0"):
            self.assertEqual(compile_lights(data), "")
            self.assertEqual(data, scene())
        data["objects"][0]["cast_shadow"] = False
        self.assertNotIn("C3D_CONTACTS", compile_lights(data))
        data = scene()
        data["lights"][0]["shadow"] = False
        self.assertNotIn("C3D_CONTACTS", compile_lights(data))

    def test_limit_and_range(self):
        data = scene()
        data["lights"] *= 11
        with self.assertRaisesRegex(ValueError, "32 luzes"):
            compile_lights(data)
        data = scene()
        data["lights"][0]["range"] = 0
        with self.assertRaisesRegex(ValueError, "alcance"):
            compile_lights(data)


if __name__ == "__main__":
    unittest.main()
