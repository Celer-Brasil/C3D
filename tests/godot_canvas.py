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
                "res://ui.gd": "func popup():\n    get_tree().get_root()",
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
    get_tree().get_root()
"""
            },
        }
        with self.assertRaisesRegex(ValueError, "ui.gd.*_on_pressed.*get_root"):
            script2d.compile_all(data)

    def test_tween_and_callable_compile(self):
        """O Tween e o metodo como Callable fazem parte do perfil desde a segunda rodada."""
        data = {"globals": {}, "scripts": {"res://ui.gd": """
extends Control
func _ready():
    $Ok.pressed.connect(_on_pressed)
    var tween := get_tree().create_tween().set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
    tween.tween_property($Ok, "position:x", 40.0, 0.25)
    tween.parallel().tween_property($Ok, "modulate:a", 1.0, 0.25)
    tween.tween_callback(_on_pressed)
    await tween.finished
func _on_pressed():
    pass
"""}}
        code = script2d.compile_all(data)
        self.assertIn('.set_trans(9)', code)
        self.assertIn('tween_property(m.get_node("Ok"),"position:x",40.0,0.25)', code)
        self.assertIn('gdMethod(m,"_on_pressed")', code)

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

    def test_nine_patch_bake(self):
        """NinePatchRect do perfil ES5: as fatias viram pixels, no tamanho do controle."""
        # 12 x 12: cantos vermelhos de 3 px, bordas cinza, centro verde. A coluna
        # x = 3 e a linha y = 3, amarelas, marcam o inicio de cada fatia central.
        src = Image.new("RGBA", (12, 12), (90, 90, 90, 255))
        for corner in ((0, 0), (9, 0), (0, 9), (9, 9)):
            src.paste(Image.new("RGBA", (3, 3), (220, 40, 40, 255)), corner)
        src.paste(Image.new("RGBA", (6, 6), (40, 200, 60, 255)), (3, 3))
        for k in range(3, 9):
            src.putpixel((3, k), (230, 210, 50, 255))
            src.putpixel((k, 3), (230, 210, 50, 255))
        def bake(**changes):
            node = dict(size=[30, 15], patch_margin_left=3, patch_margin_top=3, patch_margin_right=3, patch_margin_bottom=3)
            node.update(changes)
            return build2d.nine_patch(node, src, 1)

        def marks(image, column, exact=False):
            """Posicoes do marcador amarelo na linha y = 5 ou na coluna x = 17, as
            duas dentro das fatias (x = 15 e y = 7 seriam inicio de fatia). Escalonado,
            o filtro linear mistura o marcador com o verde: vale o canal vermelho
            (230 no amarelo, 90 no cinza, 40 no verde)."""
            line = [image.getpixel((17, k) if column else (k, 5)) for k in range(image.height if column else image.width)]
            if exact:
                return [k for k, pixel in enumerate(line) if pixel == (230, 210, 50, 255)]
            return [k for k, pixel in enumerate(line) if pixel[0] > 150]

        def holes(image):
            return sum(1 for _, _, _, alpha in image.getdata() if alpha == 0)

        # STRETCH: o centro de 6 px vira 24 x 9 de uma vez; os cantos ficam 1:1,
        # o marcador de 1 px vira 4 de largura (24 / 6) e 9 / 6 de altura.
        stretch = bake()
        self.assertEqual(stretch.size, (30, 15))
        self.assertEqual((stretch.getpixel((2, 2)), stretch.getpixel((15, 1)), stretch.getpixel((15, 8))),
                         ((220, 40, 40, 255), (90, 90, 90, 255), (40, 200, 60, 255)))
        self.assertEqual(marks(stretch, False), [3, 4, 5, 6])
        self.assertTrue(marks(stretch, True)[0] == 3 and len(marks(stretch, True)) in (1, 2))
        # TILE: tamanho natural, a ultima repeticao cortada (31 px: quatro fatias e 1 px).
        tile = bake(size=[31, 15], axis_stretch_horizontal=1, axis_stretch_vertical=1)
        self.assertEqual((marks(tile, False, True), marks(tile, True, True)), ([3, 9, 15, 21, 27], [3, 9]))
        # TILE_FIT: vezes inteiras (24 / 6 = 4; 27 / 6 = 4,5 arredonda para 5),
        # escalonadas para preencher o espaco exato, sem fresta.
        fit = bake(size=[33, 15], axis_stretch_horizontal=2, axis_stretch_vertical=2)
        self.assertEqual(marks(fit, False), [3, 8, 14, 19, 25])
        self.assertEqual(marks(fit, True), [3, 7])
        for image in (stretch, tile, fit):
            self.assertEqual(holes(image), 0)
        # Sem centro: so a area central (24 x 9) fica transparente.
        hollow = bake(draw_center=False)
        self.assertEqual((holes(hollow), hollow.getpixel((15, 1))[:3], hollow.getpixel((1, 7))[:3]), (216, (90, 90, 90), (90, 90, 90)))
        # Regiao so com cantos (6 x 6 com margens de 3): so os quatro cantos aparecem,
        # 30 x 15 menos 4 x 3 x 3. Regiao vazia: a textura inteira.
        self.assertEqual((holes(bake(region=[0, 0, 6, 6])), holes(bake(region=[0, 0, 0, 0]))), (414, 0))
        # Controle menor que as margens: as bordas encolhem juntas, sem deixar buraco.
        thin = bake(size=[4, 15])
        self.assertEqual((holes(thin), thin.getpixel((0, 0))[:3], thin.getpixel((3, 0))[:3]), (0, (220, 40, 40), (220, 40, 40)))
        zero = dict(size=[0, 15], patch_margin_left=3)
        self.assertEqual(build2d.nine_patch(zero, src, 1), None)
        self.assertEqual(zero["image"], -1)
        with self.assertRaisesRegex(ValueError, "excede o atlas"):
            bake(size=[1100, 15])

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

    def test_lambda_bodies(self):
        """Lambda com corpo de instrucoes, inline ou no bloco seguinte. Os valores
        sao os do Godot 4.8: a variavel local capturada entra por valor, a cada
        chamada, inclusive a do laco."""
        source = """
extends Node
var log = []
func _ready():
	var base := 10
	var cb := func():
		base += 1
		log.append(base)
	cb.call()
	cb.call()
	log.append(base)
	var doubled := [1, 2, 3].map(func(x): return x * 2)
	var shown := []
	for item in [1, 2, 3]:
		var later := func(): shown.append(item)
		later.call()
	var text := "a"
	var multi := func():
		text += "b"
		return text + "c"
	log.append(multi.call())
	log.append(text)
	$Btn.pressed.connect(func(): log.append("pressed"))
	$Btn.pressed.emit()
	log.append(doubled)
	log.append(shown)
"""
        scene = dict(name="Root", script="test", children=[dict(name="Btn", type="Button", position=[5, 5], size=[10, 10])])
        data = dict(scripts={"test": source}, globals={}, scenes={"scene": scene}, main="scene", aliases={}, textures={},
                    size=[256, 288])
        code = script2d.compile_all(data)
        self.assertIn('.pressed.connect(function(){', code)
        self.assertIn('m.log.push("pressed")', code)
        module = (ROOT / "platforms/godot/tree2d.js").read_text().replace("// GENERATED", rules.RUNTIME + "\n" + code)
        checks = """
const assert = require("assert").strict;
const t = module.exports(DATA, {});
t.step(0.1, null, function () {});
assert.deepEqual(t.current_scene.log, [11, 11, 10, "abc", "a", "pressed", [2, 4, 6], [1, 2, 3]]);
assert.equal(t.current_scene.is_connected("pressed", t.current_scene.get_node("Btn").pressed), false);
"""
        subprocess.run(["node", "--single-threaded", "-"], input=module + checks.replace("DATA", json.dumps(data)),
                       text=True, check=True, timeout=10)
        # Object.call dinamico continua sem suporte; a mensagem ajuda.
        with self.assertRaisesRegex(ValueError, "Método 2D sem suporte"):
            script2d.compile_script("extends Node\nfunc _ready():\n\t$Btn.call(\"show\")\n", [], set(), {}, False, {})

    def test_camera2d_script_names(self):
        """Limites, offset e anchor_mode da Camera2D pelo script. Os padroes dos
        getters sao os do Godot 4: +-10000000, ANCHOR_MODE_FIXED_TOP_LEFT = 0,
        ANCHOR_MODE_DRAG_CENTER = 1."""
        source = """
extends Node2D
var log = []
func _ready():
	var cam: Camera2D = $Cam
	log.append(cam.get_limit_left())
	cam.set_limit_left(100)
	cam.limit_top = 50
	cam.limit_enabled = true
	log.append([cam.get_limit_left(), cam.get_limit_top(), cam.get_limit_right(), cam.get_limit_bottom()])
	cam.anchor_mode = Camera2D.ANCHOR_MODE_FIXED_TOP_LEFT
	log.append(cam.get_anchor_mode())
	cam.set_anchor_mode(Camera2D.ANCHOR_MODE_DRAG_CENTER)
	log.append(cam.anchor_mode)
	cam.set_offset(Vector2(4, 6))
	log.append(cam.get_offset())
"""
        for retained in (False, True):
            scene = dict(name="Root", script="test", children=[dict(name="Cam", type="Camera2D", enabled=True, center=True,
                                                                    camera_offset=[0, 0], position=[0, 0])])
            data = dict(scripts={"test": source}, globals={}, scenes={"scene": scene}, main="scene", aliases={}, textures={},
                        size=[256, 288], retained=retained)
            module = (ROOT / "platforms/godot/tree2d.js").read_text().replace("// GENERATED", rules.RUNTIME + "\n" + script2d.compile_all(data))
            checks = """
const assert = require("assert").strict;
const t = module.exports(DATA, {});
t.step(0, null, function () {});
assert.deepEqual(t.current_scene.log, [-10000000, [100, 50, 10000000, 10000000], 0, 1, [4, 6]]);
"""
            with self.subTest(retained=retained):
                subprocess.run(["node", "--single-threaded", "-"], input=module + checks.replace("DATA", json.dumps(data)),
                               text=True, check=True, timeout=10)

    def test_progress_fill_is_opaque(self):
        """O preenchimento do ProgressBar entra opaco, achatado sobre o fundo da própria
        barra: as cores do tema padrão do Godot 4.8 (fundo 30%, branco 40%) sobre um
        fundo conhecido. Não depende de System.setAlpha, que direto no painel da S31
        mistura com um pixel que o firmware não lê."""
        theme = [{"bg": "1a1a1a4d"}, {"bg": "ffffff66", "border": "808080ff", "radii": [6, 6, 6, 6]}]
        fill = build2d.progress_fill(theme, (200, 100, 50))
        # 0.3 * (26, 26, 26) + 0.7 * (200, 100, 50) = (147, 78, 43); 0.4 * branco + 0.6 disso.
        self.assertEqual(fill["bg"], "be9580ff")
        self.assertEqual((fill["border"], fill["radii"]), ("808080ff", [6, 6, 6, 6]))
        self.assertEqual(theme[1]["bg"], "ffffff66")  # o tema lido do Godot não muda
        opaque = build2d.progress_fill([{"bg": "000000ff"}, {"bg": "ff0000ff"}], (200, 100, 50))
        self.assertEqual(opaque["bg"], "ff0000ff")
        style = build2d.style565(fill, 1)
        self.assertEqual(style[1], 255)

    def test_integer_division_match_and_multiline(self):
        """Os valores sao os do Godot 4.8: int por int da divisao inteira, truncada
        em direcao ao zero; com um float, real; `%` so existe entre inteiros; o
        match aceita varios padroes por ramo; um literal em varias linhas e uma
        declaracao so."""
        source = """
extends Node
var log = []
const PONTOS := [
	1,
	2,
]
const SALA := 7
@onready var nos := [
	$A,
]
var d := {
	"a": 1,
	"b": 2,
}
func _kind(k) -> String:
	match k:
		1, 2:
			return "baixo"
		SALA, 9:
			return "sala"
		_:
			return "outro"
func _ready():
	var cols: int = 3
	var total := 0
	for k in 5:
		total += k / 2
	log.append([5 / 2, -7 / 2, 7 % 3, -7 % 3, 9 / 2.0, 9.0 / 2, 9 / cols, 9 / 7, total, 7 / -2])
	log.append([_kind(1), _kind(2), _kind(4), _kind(9), _kind(2 + 0)])
	log.append([PONTOS, d, nos.size(), d.size() / 1])
	log.append([_ratio(2), _par(10)])
	var q := 5
	var r := 2.0
	var w := 7
	q /= 2
	r /= 2
	w %= 3
	log.append([q, r, w])
func _ratio(n):
	return 9 / (n * 1.0)
func _par(n):
	# Sem tipo nenhum dos dois lados: decide pelo valor em tempo de execucao.
	return n / 2
"""
        scene = dict(name="Root", script="test", children=[dict(name="A", type="Node")])
        data = dict(scripts={"test": source}, globals={}, scenes={"scene": scene}, main="scene", aliases={}, textures={},
                    size=[256, 288])
        code = script2d.compile_all(data)
        self.assertIn("gdInt(5/2)", code)
        self.assertIn("(9/2.0)", code)
        self.assertIn("gdInt(9/_cols)", code)
        self.assertIn("(9/mul(_n,1.0))", code)
        self.assertIn("gdDiv(_n,2)", code)
        self.assertIn("_q=gdInt(_q/2);", code)
        self.assertIn("_r=(_r/2);", code)
        self.assertIn("_w=(_w%3);", code)
        module = (ROOT / "platforms/godot/tree2d.js").read_text().replace("// GENERATED", rules.RUNTIME + "\n" + code)
        checks = """
const assert = require("assert").strict;
const t = module.exports(DATA, {});
t.step(0, null, function () {});
assert.deepEqual(t.current_scene.log, [[2, -3, 1, -1, 4.5, 4.5, 3, 1, 4, -3],
  ["baixo", "baixo", "outro", "sala", "baixo"], [[1, 2], {a: 1, b: 2}, 1, 2], [4.5, 5], [2, 1, 1]]);
"""
        subprocess.run(["node", "--single-threaded", "-"], input=module + checks.replace("DATA", json.dumps(data)),
                       text=True, check=True, timeout=10)
        # `%` com float nem compila no Godot: o tradutor diz o mesmo.
        with self.assertRaisesRegex(ValueError, "% so entre inteiros"):
            script2d.compile_script("extends Node\nfunc f():\n\treturn 7 % 2.5\n", [], set(), {}, False, {})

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
