"""Regression checks for disposable Godot imports and APP1 compilation."""

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from platforms.godot.aot.ir import direct_waits
from platforms.godot.dynamics.lod import fit_plain_props
from platforms.godot.import_compat import externalize


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.scene = self.work / "hud.tscn"
        self.source = 'extends Control\nclass_name PanelUI\nconst S = "texto"\n'
        self.scene.write_text(
            '[gd_scene format=3]\n\n'
            '[ext_resource type="Theme" path="res://a.tres" id="c3d_GD_a"]\n\n'
            '[sub_resource type="GDScript" id="GD_a"]\n'
            'script/source = ' + json.dumps(self.source) + '\n\n'
            '[node name="UI" type="Control"]\n'
            '; script = SubResource("GD_a")\n'
            'script = SubResource("GD_a")\n'
            'tooltip_text = "SubResource(\\"GD_a\\")"\n'
        )
        self.log = ('SCRIPT ERROR: Parse Error: "class_name" isn\'t allowed in built-in scripts.\n'
                    '    at: GDScript::reload (res://hud.tscn::GD_a:2)\n')

    def test_only_rejected_resource_is_rewritten(self):
        before = self.scene.read_bytes()
        for log in ("", self.log.replace("GD_a", "GD_b"), self.log.replace("class_name", "wrong")):
            self.assertEqual(externalize(self.work, log), 0)
            self.assertEqual(self.scene.read_bytes(), before)
        self.assertEqual(externalize(self.work, self.log), 1)
        self.assertEqual((self.work / "hud_GD_a.gd").read_text(), self.source)
        text = self.scene.read_text()
        self.assertIn('path="res://hud_GD_a.gd" id="c3d_GD_a_"', text)
        self.assertIn('\nscript = ExtResource("c3d_GD_a_")', text)
        self.assertIn('; script = SubResource("GD_a")', text)
        self.assertIn('tooltip_text = "SubResource(\\"GD_a\\")"', text)
        self.assertEqual(externalize(self.work, self.log), 0)

    def test_conflict_keeps_existing_script(self):
        path = self.work / "hud_GD_a.gd"
        path.write_text("existing")
        before = self.scene.read_bytes()
        with self.assertRaisesRegex(ValueError, "Conflito"):
            externalize(self.work, self.log)
        self.assertEqual(path.read_text(), "existing")
        self.assertEqual(self.scene.read_bytes(), before)

    def test_outside_project_is_ignored(self):
        work = self.work / "child"
        work.mkdir()
        self.assertEqual(externalize(work, self.log.replace("hud.tscn", "../hud.tscn")), 0)

    def test_wait_requires_direct_signal_and_supported_timer_options(self):
        ir = [(2, "call_method_bind", dict(method="SceneTree.create_timer", target="timer", args="[param[3]:float]")),
              (2, "get_named", dict(source="timer", name="timeout", target="signal")),
              (2, "await", dict(operand="signal", target="result"))]
        converted = direct_waits(ir, False)
        self.assertEqual(converted[-1], (2, "await_timer", dict(operand="signal", target="result", source="param[3]:float")))
        for flags in (["param[1]:bool"], ["const[1]=false:bool", "param[2]:bool"]):
            with_options = copy.deepcopy(ir)
            with_options[0][2]["args"] = "[param[3]:float, " + ", ".join(flags) + "]"
            timer = direct_waits(with_options, False)[-1]
            self.assertEqual(timer[1], "await_timer")
            self.assertEqual(timer[2]["timer_flags"], flags)
        for field, value in [("args", "[param[3]:float, const[1]=false:bool, const[1]=false:bool, const[2]=true:bool]"), ("target", "different")]:
            changed = copy.deepcopy(ir)
            changed[0][2][field] = value
            self.assertEqual(direct_waits(changed, True), changed)

    def test_lod_only_reduces_plain_props(self):
        surface = dict(points=[[x/25, y/25, 0] for y in range(26) for x in range(26)],
                       indices=[v for i in range(25*26) if i%26 < 25
                                for v in (i, i+1, i+26, i+1, i+27, i+26)])
        textured = dict(surface, uv=[p[:2] for p in surface["points"]])
        before = copy.deepcopy(textured)
        fit_plain_props([dict(surfaces=[surface, textured])], 1250+180)
        self.assertEqual(textured, before)
        self.assertTrue(12 <= len(surface["indices"])//3 <= 180)
        self.assertLess(max(surface["indices"]), len(surface["points"]))

