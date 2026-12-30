"""Regressões offline do perfil 2D. O teste com jogos reais é godot_projects.py."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build2d, script2d, rules, native2d  # noqa: E402


class CanvasTest(unittest.TestCase):
    def test_report_includes_scene_and_multiple_scripts(self):
        data = {
            "globals": {},
            "errors": ["res://level.tscn: NavigationRegion2D"],
            "scripts": {
                "res://unit.gd": "func turn():\n    rotate(1)\nfunc run():\n    apply_central_impulse(Vector2.UP)",
                "res://ui.gd": "func popup():\n    get_tree().create_tween()",
            },
        }
        with self.assertRaises(ValueError) as error:
            script2d.compile_all(data)
        for detail in ["level.tscn: NavigationRegion2D", "unit.gd: turn:", "unit.gd: run:", "ui.gd: popup:"]:
            self.assertIn(detail, str(error.exception))
        self.assertIn("scripts", data)

    def test_unsupported_method_in_inactive_branch(self):
        data = {
            "globals": {},
            "scripts": {
                "res://ui.gd": """
extends Control
func _on_pressed():
    get_tree().create_tween()
"""
            },
        }
        with self.assertRaisesRegex(ValueError, "ui.gd.*_on_pressed.*create_tween"):
            script2d.compile_all(data)

    def test_string_literals(self):
        line = 'text = "$Other/#X %Foo a = b" # $Hidden'
        self.assertEqual(script2d.normalize(line), 'text = "$Other/#X %Foo a = b"')

    def test_native_eligibility(self):
        def check(body):
            data = dict(
                scripts={"test": "extends CharacterBody2D\nfunc _ready():\n    " + body},
                globals={},
                main="scene",
                scenes={"scene": dict(type="Node", children=[])},
                physics2d=dict(ticks=120),
                native2d=True,
            )
            script2d.compile_all(data)
            native2d.check_scene(data)

        check("get_floor_normal() # position, floor_snap_length, [")
        check("get_platform_velocity()")
        check("get_position_delta()")
        check("set_collision_mask_value(1, false)")
        for line in [
            "position.x = 5",
            "global_position = Vector2.ZERO",
            "floor_snap_length = 1",
            "collision_mask = 0",
            "queue_free()",
            "reparent(self)",
            "add_sibling(self)",
            'set_deferred("rotation", 2)',
        ]:
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "física|formas fixas"):
                check(line)

    def test_native_limits(self):
        root = dict(type="Node2D", children=[])
        body = dict(type="StaticBody2D", children=[], position=[0, 0])
        data = dict(main="main", scenes={"main": root}, physics2d=dict(ticks=120, fixed_shapes=True))
        root["children"] = [body] * 30
        native2d.check_scene(data)
        root["children"].append(body)
        with self.assertRaisesRegex(ValueError, "30 corpos"):
            native2d.check_scene(data)
        root["children"] = [body]
        body["position"] = [-32768, 32768]
        with self.assertRaisesRegex(ValueError, "Q16.16"):
            native2d.check_scene(data)
        body["position"] = [0, 0]
        body["children"] = [dict(type="CollisionShape2D", disabled=False, position=[0, 0], children=[])] * 257
        with self.assertRaisesRegex(ValueError, "256 formas"):
            native2d.check_scene(data)

    def test_touch_profile(self):
        actions = {"actions": dict.fromkeys(["move_left", "move_right", "jump"])}
        buttons = build2d.touch_controls(actions, "move_left,move_right:jump")
        self.assertEqual([b[-1] for b in buttons], ["LEFT", "RIGHT", "JUMP"])
        self.assertEqual([b[1] for b in buttons], [0, 0, 1])
        for invalid in ["jump", ":", "jump:jump", "typo:", "jump,:move_left"]:
            with self.assertRaises(ValueError):
                build2d.touch_controls(actions, invalid)

    def test_tile_colliders(self):
        boxes = [[x, 0, 16, 16, 1, 1, False] for x in (0, 16, 48)]
        boxes.extend([[0, 16, 32, 16, 1, 1, False], [32, 0, 16, 16, 1, 1, True]])
        merged = build2d.merge_cells(boxes)
        self.assertIn([0, 0, 32, 32, 1, 1, False], merged)
        self.assertIn([32, 0, 16, 16, 1, 1, True], merged)
        self.assertEqual(len(merged), 3)

    def test_transparency_key(self):
        sprite = Image.new("RGBA", (1, 1), (255, 0, 255, 255))
        self.assertNotEqual(build2d.transparent_key([sprite]), 0xF81F)

    def test_button_strips(self):
        # Textura de 32 px a 0,75. A cópia física preserva todos os pixels,
        # inclusive a borda e os pixels com chave de transparência.
        sheet = Image.new("RGB", (348, 27))
        for x in range(24):
            sheet.putpixel((27 + x, 23), (x, 67, 99))
        data = dict(
            retained=True,
            scale=0.75,
            key=0xF81F,
            images=[[36, 0, 32, 32]],
            scenes={"tile": dict(type="TextureButton", texture_normal=0)},
        )
        result = build2d.button_strips(sheet, data)
        self.assertEqual(data["strips"][0], [0, 36, 32, 32, 16])
        self.assertEqual(result.size, (384, 51))
        self.assertEqual(sheet.tobytes(), result.crop((0, 0, *sheet.size)).tobytes())
        for x in range(0, 384, 24):
            self.assertEqual(
                result.crop((x, 27, x + 24, 51)).tobytes(), sheet.crop((27, 0, 51, 24)).tobytes()
            )
        full = Image.new("RGB", (1024, 1024))
        del data["strips"]
        self.assertIs(build2d.button_strips(full, data), full)
        self.assertNotIn("strips", data)
        data["images"] = [[0, 0, 256, 256]]
        self.assertIs(build2d.button_strips(sheet, data), sheet)

    def test_empty_atlas(self):
        with tempfile.TemporaryDirectory() as tmp:
            scene = {"images": [], "scenes": {}, "size": [1280, 800], "background": "000000ff"}
            build2d.atlas(scene, Path(tmp))
            self.assertEqual(scene["scale"], 0.75)
            with Image.open(Path(tmp) / "atlas.png") as image:
                self.assertEqual(image.size, (1, 1))

    def test_typed_arithmetic(self):
        code = script2d.compile_script(
            """
extends Node
const SCALE: int = 2
func calculate(a: float, b: int):
    var step: int = 3
    return (a + b) * (SCALE - step)
func other(a, b):
    return (a + b) * 2
""",
            {},
        )
        self.assertIn("((_a + _b) * (m.SCALE - _step))", code)
        self.assertIn("mul(gdAdd(_a,_b),2)", code)

    def test_local_signal(self):
        data = dict(
            scripts={"test": "extends Button\nvar count = 0\nfunc clicked():\n    count += 1"},
            globals={},
            main="button",
            textures={},
            aliases={},
            size=[300, 200],
            scenes={
                "button": dict(
                    type="Button",
                    name="Check",
                    script="test",
                    links=[["pressed", ".", "clicked"]],
                    children=[],
                    size=[16, 16],
                    position=[0, 0],
                )
            },
        )
        module = (
            (ROOT / "platforms/godot/tree2d.js")
            .read_text()
            .replace("// GENERATED", rules.RUNTIME + "\n" + script2d.compile_all(data))
        )
        checks = """
const assert = require("assert").strict;
const t = module.exports(DATA, {});
const b = t.current_scene;
b.emit_signal("pressed");
assert.equal(b.count,1);
assert.ok(b.is_connected("pressed",b.clicked));
assert.equal(b.pressed.connect(b.clicked),31);
b.pressed.emit();
assert.equal(b.count,2);
b.pressed.disconnect(b.clicked);
b.emit_signal("pressed");
assert.equal(b.count,2);
"""
        subprocess.run(
            ["node", "-"],
            input=module + checks.replace("DATA", json.dumps(data)),
            text=True,
            check=True,
            timeout=10,
        )

    def test_runtime(self):
        source = """
extends Node
signal changed(value: int)
var total: int = 0:
    set(v):
        total = v
        changed.emit(v)
@onready var timer: Timer = $Timer
func _ready():
    position = Vector2() + Vector2.RIGHT * 3 + Vector2i.ONE
    changed.connect(_on_changed)
    timer.start()
func _on_changed(v):
    %Result.text = str(v)
func timeout():
    var points = []
    for i: int in 4:
        points.append(Vector2i(i, 2))
    total += len(points.filter(func(p): return p.y == 2))
func pressed():
    timer.paused = not timer.paused
"""
        scene = dict(
            name="Root",
            script="test",
            children=[
                dict(name="Result", type="Label", unique=True, text="0"),
                dict(name="Timer", type="Timer", wait_time=0.1, links=[["timeout", ".", "timeout"]]),
                dict(
                    name="Button",
                    type="Button",
                    action_mode=1,
                    position=[5, 5],
                    size=[10, 10],
                    links=[["pressed", ".", "pressed"]],
                ),
            ],
        )
        data = dict(
            scripts={"test": source},
            globals={},
            scenes={"scene": scene},
            main="scene",
            aliases={},
            textures={},
            size=[256, 288],
        )
        module = (
            (ROOT / "platforms/godot/tree2d.js")
            .read_text()
            .replace("// GENERATED", rules.RUNTIME + "\n" + script2d.compile_all(data))
        )
        checks = """
const assert = require("assert").strict;
const t = module.exports(DATA, {});
const label=t.current_scene.get_node("%Result");
assert.deepEqual(t.current_scene.position,[4,1]);
t.current_scene.position=[0,0];
t.step(0.1,null);
assert.equal(label.text,"4");
t.step(0,[8,8]);
t.step(0,null);
t.step(0.1,null);
assert.equal(label.text,"4");
t.step(0,[8,8]);
t.step(0,null);
t.step(0.1,null);
assert.equal(label.text,"8");
"""
        subprocess.run(
            ["node", "-"],
            input=module + checks.replace("DATA", json.dumps(data)),
            text=True,
            check=True,
            timeout=10,
        )


if __name__ == "__main__":
    unittest.main()
