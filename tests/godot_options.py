"""Portable export profile validation, without launching Godot or a device."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import export_options as options  # noqa: E402


class ExportOptionsTest(unittest.TestCase):
    def test_no_profile_preserves_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"C3D_NATIVE_APP": "1"}
            options.configure(env, options.load(folder))
            self.assertEqual(env, {"C3D_NATIVE_APP": "1"})

    def test_portable_pinpal(self):
        data = options.load(ROOT / "tests/fixtures/pinpal")
        env = {}
        options.configure(env, data)
        self.assertEqual(env, {
            "C3D_NATIVE_APP": "1", "C3D_APP_SCALE": "2", "C3D_APP_NODES": "160",
            "C3D_APP_BULLET_KIB": "1152", "C3D_APP_FAST_PAINT": "1", "C3D_PROFILE": "1",
            "C3D_TOUCH": "move_left,move_right:turn_left,turn_right,launch",
        })
        self.assertEqual(data["android_renderer"], "mobile")

    def test_unsaved_choices_and_explicit_overrides(self):
        data = options.load(ROOT / "tests/fixtures/pinpal", json.dumps({
            "version": 1, "runtime": "physics2d", "profile": False,
        }))
        env = {"C3D_PROFILE": "1"}
        options.configure(env, data)
        self.assertEqual(env, {"C3D_PROFILE": "1", "C3D_NATIVE_APP": "1"})

    def test_legacy_profiles_cannot_enable_a_script_runtime(self):
        for profile in ({}, {"runtime": "default"}, {"runtime": "physics2d"}, {"runtime": "app1"}):
            env = {"C3D_NATIVE_APP": "0", "C3D_PHYSICS_2D": "script"}
            options.configure(env, profile)
            self.assertEqual(env, {"C3D_NATIVE_APP": "1"})

    def test_compact_runtime_is_opt_in(self):
        data = options.load(".", '{"version":1,"runtime":"app1","compact_runtime":true}')
        env = {}
        options.configure(env, data)
        self.assertEqual(env, {"C3D_NATIVE_APP": "1", "C3D_APP_COMPACT": "1"})
        env["C3D_APP_COMPACT"] = "0"
        options.configure(env, data)
        self.assertEqual(env["C3D_APP_COMPACT"], "0")

    def test_wheel_visual_contact_is_opt_in(self):
        data = options.load(".", '{"version":1,"runtime":"app1","wheel_visual_contact":true}')
        env = {}
        options.configure(env, data)
        self.assertEqual(env, {"C3D_NATIVE_APP":"1", "C3D_APP_WHEEL_FIT":"1"})

    def test_sd_resources_are_opt_in(self):
        data = options.load(".", '{"version":1,"runtime":"app1","sd_assets":true}')
        env = {}
        options.configure(env, data)
        self.assertEqual(env, {"C3D_NATIVE_APP": "1", "C3D_APP_SD_ASSETS": "1"})
        env["C3D_APP_SD_ASSETS"] = "0"
        options.configure(env, data)
        self.assertEqual(env["C3D_APP_SD_ASSETS"], "0")

    def test_independent_source_and_post_clip_limits(self):
        data = options.load(".", '{"version":1,"triangle_budget":12000,"raster_triangles":6600}')
        env = {}
        options.configure(env, data)
        self.assertEqual(env, {"C3D_NATIVE_APP": "1", "C3D_APP_TRIANGLES": "12000", "C3D_APP_RASTER_TRIANGLES": "6600"})
        limits = options.load(".", '{"version":1,"triangle_budget":16000,"raster_triangles":16000}')
        self.assertEqual(limits["triangle_budget"], limits["raster_triangles"])

    def test_no_tool_paths_and_strict_types(self):
        for key, value in [
            ("GDNC", "/usr/bin/false"), ("C3D_ROOT", "/tmp"), ("version", True), ("version", 2),
            ("runtime", "js"), ("touch", "jump"), ("touch", 3), ("fast_paint", 1), ("wheel_visual_contact", 1), ("compact_runtime", 1), ("sd_assets", "1"),
            ("android_renderer", "desktop"), ("nodes", True), ("nodes", 0), ("nodes", 769),
            ("instances", 0), ("instances", 33), ("instances", True), ("recycle", 1),
            ("scale", 3), ("scale", 4.5), ("bullet_kib", 511), ("bullet_kib", 1537),
            ("triangle_budget", 4998), ("triangle_budget", 5001), ("triangle_budget", 16002),
            ("raster_triangles", 1022), ("raster_triangles", 6601), ("raster_triangles", 16002),
        ]:
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, options.FILENAME):
                options.load(".", json.dumps({"version": 1, key: value}))
        for text in ("{", "[]", "null", "{}"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, options.FILENAME):
                options.load(".", text)


if __name__ == "__main__":
    unittest.main()
