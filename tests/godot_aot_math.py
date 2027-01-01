"""APP1 2D: funções matemáticas e load() pelo caminho real (GDNC, g++ e os headers do APP1).

O 2D não tem libm na S31, então as rotinas de math.h são próprias. O teste exporta
uma cena 2D cujo script usa cada função, roda o C++ gerado no host e compara cada
valor com o Godot 4.8 (referência gravada em hex float32; transcendentais admitem
poucos ULPs porque o Godot calcula em double). Também cobre os três resultados de
load(): literal de recurso da cena dobra como preload, literal ausente e caminho
variável falham a exportação dizendo o que fazer. LoadFoldingTest repete o caso 3D
do PinPal (amostra carregada atribuída a stream) só com o emissor.

    GDNC=... .venv/bin/python -m unittest tests.godot_aot_math
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.aot.ir import MATH_METHODS  # noqa: E402

AOT = ROOT / "platforms/godot/aot"
SDK = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
GDNC = os.environ.get("GDNC") or shutil.which("gdnc")
GODOT = os.environ.get("GODOT") or shutil.which("godot")
LOAD_HINT = "load() só aceita caminho literal de um recurso que a cena já referencia; use preload ou o stream da cena"

# The same script runs in Godot (oracle) and in the generated C++.
SCRIPT = """extends Control

var out := []
var tex_load
var first := preload("res://a.png")
var tex_preload := preload("res://z.png")

func _ready() -> void:
	var v1 := Vector2(1, 2)
	var v2 := Vector2(4, 6)
	out.append(abs(-2))
	out.append(abs(-2) == 2)
	out.append(abs(-2.0))
	out.append(abs(-2.0) == 2.0)
	out.append(absi(-7))
	out.append(absf(-2.5))
	out.append(sign(-2))
	out.append(sign(-2.5))
	out.append(sign(v1))
	out.append(floor(-2))
	out.append(round(2.5))
	out.append(round(-2.5))
	out.append(maxf(1, 2.5))
	out.append(maxf(1, 2.5) == 2.5)
	out.append(minf(1, 2.5))
	out.append(clampf(5.0, 0.0, 3.0))
	out.append(clamp(-5, 0, 3))
	out.append(clamp(2, 0, 3))
	out.append(v1.clamp(Vector2.ZERO, v2))
	out.append(sqrt(16.0))
	out.append(sin(2.5))
	out.append(cos(2.5))
	out.append(tan(0.5))
	out.append(atan(2.5))
	out.append(atan2(2.5, 1.0))
	out.append(asin(-0.7))
	out.append(acos(0.3))
	out.append(floorf(-2.5))
	out.append(ceilf(-2.5))
	out.append(roundf(0.5))
	out.append(lerpf(1.0, 5.0, 0.25))
	out.append(lerp(1, 5, 0.25))
	out.append(v1.lerp(v2, 0.25))
	out.append(signf(-2.5))
	out.append(pow(2.0, 10.0))
	out.append(pow(27.0, 1.0 / 3.0))
	out.append(pow(-2.0, 3.0))
	out.append(exp(1.0))
	out.append(log(1000.0))
	out.append(fmod(-7.5, 2.0))
	out.append(fposmod(-7.5, 2.0))
	out.append(posmod(-7, 3))
	out.append(snapped(2.6, 0.5))
	out.append(snapped(7, 3))
	out.append(deg_to_rad(90.0))
	out.append(rad_to_deg(1.0))
	out.append(ease(0.5, 2.0))
	out.append(is_equal_approx(1.0, 1.000001))
	out.append(is_equal_approx(1.0, 1.001))
	out.append(move_toward(0.0, 1.0, 0.1))
	out.append(rotate_toward(0.0, 1.0, 0.1))
	out.append(lerp_angle(0.0, 1.0, 0.5))
	out.append(angle_difference(0.0, 1.0))
	out.append(v1.distance_to(v2))
	out.append(v1.distance_squared_to(v2))
	out.append(v1.length())
	out.append(v1.length_squared())
	out.append(v1.direction_to(v2))
	out.append(v1.dot(v2))
	out.append(v1.cross(v2))
	out.append(v1.angle())
	out.append(v1.angle_to(v2))
	out.append(v1.angle_to_point(v2))
	out.append(v1.rotated(0.5))
	out.append(v1.limit_length(1.0))
	out.append(v1.move_toward(v2, 1.0))
	out.append(v1.min(v2))
	out.append(v1.max(v2))
	out.append(v1.abs())
	out.append(v1.floor())
	out.append(Vector2(1.5, -2.5).round())
	out.append(Vector2.from_angle(0.5))
	tex_load = load("res://z.png")
"""

# Godot 4.8.stable, one entry per out.append() above, in the driver's format:
# i:<int>, b:<0|1>, f:<float32 bytes>, v:<x bytes>+<y bytes>.
REFERENCE = """
i:2 b:1 f:00000040 b:1 i:7 f:00002040 i:-1 f:000080bf v:0000803f+0000803f i:-2 f:00004040
f:000040c0 f:00002040 b:1 f:0000803f f:00004040 i:0 i:2 v:0000803f+00000040 f:00008040
f:7835193f f:bf174dbf f:7bda0b3f f:6c5b983f f:6c5b983f f:738046bf f:af0fa23f f:000040c0
f:000000c0 f:0000803f f:00000040 f:00000040 v:0000e03f+00004040 f:000080bf f:00008044 f:00004040
f:000000c1 f:54f82d40 f:550cdd40 f:0000c0bf f:0000003f i:2 f:00002040 i:6 f:db0fc93f f:e12e6542
f:0000803e b:1 b:0 f:cdcccc3d f:cdcccc3d f:0000003f f:0000803f f:0000a040 f:0000c841 f:bd1b0f40
f:0000a040 v:9a99193f+cdcc4c3f f:00008041 f:000000c0 f:0db78d3f f:d5adfebd f:38636d3f
v:2070a6bd+88030f40 v:2ef9e43e+2ef9643f v:cdcccc3f+33333340 v:0000803f+00000040
v:00008040+0000c040 v:0000803f+00000040 v:0000803f+00000040 v:00000040+000040c0
v:40a9603f+4477f53e
""".split()

DRIVER = r"""
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
using namespace app;

static void hex32(char *b, float x) {
    uint8_t u[4];
    memcpy(u, &x, 4);
    sprintf(b, "%02x%02x%02x%02x", u[0], u[1], u[2], u[3]);
}
static std::string show(V v) {
    char b[16], y[16];
    if (v.t == REAL) { hex32(b, v.x); return std::string("f:") + b; }
    if (v.t == INT) { sprintf(b, "%d", v.i); return std::string("i:") + b; }
    if (v.t == BOOL) return std::string("b:") + (v.i ? "1" : "0");
    if (v.vector()) { hex32(b, v.x); hex32(y, v.y); return std::string("v:") + b + "+" + y; }
    if (v.t == STR) return std::string("s:") + str(v);
    return "?";
}

int main() {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    assert(!error);
    auto &props = nodes[root].v;
    V out = props[FIELD_out];
    std::string line;
    for (int i = 0; i < length(out); ++i) {
        if (i) line += ' ';
        line += show(at(out, i));
    }
    printf("TRACE %s\n", line.c_str());
    V loaded = props[FIELD_tex_load], preloaded = props[FIELD_tex_preload];
    printf("LOAD %d %d %d\n", loaded.t, loaded.i, preloaded.i);
    return 0;
}
"""

ORACLE = """extends SceneTree

func show(x) -> String:
	if x is float:
		var b := PackedByteArray()
		b.resize(4)
		b.encode_float(0, x)
		return "f:%02x%02x%02x%02x" % [b[0], b[1], b[2], b[3]]
	if x is int:
		return "i:%d" % x
	if x is bool:
		return "b:%d" % int(x)
	if x is Vector2:
		return "v:%s+%s" % [show(x.x).substr(2), show(x.y).substr(2)]
	return "?"

func _initialize() -> void:
	var scene = load("res://main.tscn").instantiate()
	root.add_child(scene)
	await process_frame
	var parts := []
	for x in scene.out:
		parts.append(show(x))
	print("TRACE " + " ".join(parts))
	quit()
"""


def write_project(folder, script=SCRIPT):
    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.godot").write_text(
        'config_version=5\n\n[application]\nconfig/name="AotMath"\nrun/main_scene="res://main.tscn"\n\n'
        "[display]\nwindow/size/viewport_width=1024\nwindow/size/viewport_height=600\n"
    )
    (folder / "main.tscn").write_text(
        '[gd_scene format=3]\n\n[ext_resource type="Texture2D" path="res://a.png" id="1"]\n'
        '[ext_resource type="Texture2D" path="res://z.png" id="3"]\n'
        '[ext_resource type="Script" path="res://main.gd" id="2"]\n\n'
        '[node name="Main" type="Control"]\noffset_right = 1024.0\noffset_bottom = 600.0\nscript = ExtResource("2")\n\n'
        '[node name="Other" type="TextureRect" parent="."]\noffset_right = 16.0\noffset_bottom = 16.0\ntexture = ExtResource("1")\n\n'
        '[node name="Dot" type="TextureRect" parent="."]\noffset_right = 16.0\noffset_bottom = 16.0\ntexture = ExtResource("3")\n'
    )
    (folder / "main.gd").write_text(script)
    Image.new("RGBA", (8, 8), (255, 128, 0, 255)).save(folder / "z.png")
    Image.new("RGBA", (8, 8), (0, 200, 255, 255)).save(folder / "a.png")


def export(project, out=None):
    env = dict(os.environ, GDNC=GDNC)
    if out:
        env["C3D_AOT_INSPECT"] = str(out)
    return subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", str(project), "--native-app", "--check"],
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
    )


def ulp(hex_a, hex_b):
    a = struct.unpack("<I", bytes.fromhex(hex_a))[0]
    b = struct.unpack("<I", bytes.fromhex(hex_b))[0]
    if a >> 31:
        a = 0x80000000 - a
    if b >> 31:
        b = 0x80000000 - b
    return abs(a - b)


def difference(actual, expected):
    """None for different kinds; otherwise the largest ULP gap inside the value."""
    kind, _, a = actual.partition(":")
    other, _, b = expected.partition(":")
    if kind != other or kind not in ("f", "v", "i", "b"):
        return None
    if kind in ("f", "v"):
        parts_a, parts_b = a.split("+"), b.split("+")
        if len(parts_a) != len(parts_b):
            return None
        return max(ulp(x, y) for x, y in zip(parts_a, parts_b))
    return 0 if a == b else None


def godot_trace(project):
    local = project.parent / "godot"
    shutil.copytree(project, local, ignore=shutil.ignore_patterns(".godot"))
    (local / "oracle.gd").write_text(ORACLE)
    oracle = [GODOT, "--headless", "--path", local]
    subprocess.run([*oracle, "--import"], check=True, timeout=120, capture_output=True)
    run = subprocess.run([*oracle, "--script", "res://oracle.gd"], check=True, text=True,
                         capture_output=True, timeout=60)
    assert "ERROR:" not in run.stdout + run.stderr, run.stdout + run.stderr
    shutil.rmtree(local)
    (line,) = [s for s in run.stdout.splitlines() if s.startswith("TRACE ")]
    return line[6:].split()


@unittest.skipUnless(GDNC, "defina GDNC com o compilador Godot 4.8.stable.gdnc")
class AotMathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.project = cls.work / "project"
        write_project(cls.project)
        result = export(cls.project, out=cls.work / "inspect")
        assert result.returncode == 0 and "C3D 2D OK" in result.stdout, result.stdout
        cls.app = (cls.work / "inspect" / "app.cpp").read_text()
        symbols = json.loads((cls.work / "inspect" / "symbols.json").read_text())
        host = cls.work / "inspect" / "math_replay.cpp"
        host.write_text(
            '#include "app.cpp"\n#include "host.cpp"\n'
            + "".join(f"#define FIELD_{name} {symbols['fields'][name]}\n"
                      for name in ("out", "tex_load", "tex_preload"))
            + DRIVER
        )
        binary = cls.work / "replay"
        subprocess.run(
            ["g++", "-std=c++17", "-g", "-O1", "-fwrapv", "-no-pie", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all", "-DC3D_TEST", "-I", str(cls.work / "inspect"), "-I", str(AOT),
             "-I", str(SDK / "tools/native/common"), str(host), "-o", str(binary)],
            check=True, timeout=180,
        )
        run = subprocess.run([binary], cwd=cls.work, text=True, capture_output=True, timeout=60, check=True)
        assert "runtime error:" not in run.stderr, run.stderr
        cls.trace = run.stdout

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_math_method_has_a_runtime_case(self):
        cases = set(re.findall(r"case (M_\w+)", (AOT / "math.h").read_text()))
        self.assertEqual({f"M_{name}" for name in MATH_METHODS} - cases, set())
        self.assertIn("#define WITH_MATH 1", self.app.splitlines())

    def test_values_match_godot(self):
        (line,) = [s for s in self.trace.splitlines() if s.startswith("TRACE ")]
        actual = line[6:].split()
        self.assertEqual(len(actual), len(REFERENCE), (len(actual), len(REFERENCE)))
        worst = 0
        for index, (got, want) in enumerate(zip(actual, REFERENCE)):
            gap = difference(got, want)
            self.assertIsNotNone(gap, f"out[{index}]: {got} != {want} (Godot)")
            self.assertLessEqual(gap, 8, f"out[{index}]: {got} está a {gap} ULPs de {want} (Godot)")
            worst = max(worst, gap)
        print(f"APP1 math == Godot em {len(actual)} valores, desvio máximo {worst} ULP")

    def test_load_folds_a_scene_resource_like_preload(self):
        (load,) = [s for s in self.trace.splitlines() if s.startswith("LOAD ")]
        kind, load_id, preload_id = map(int, load.split()[1:])
        self.assertEqual(kind, 2, load)  # TYPE_INT: the atlas image, never the path text
        self.assertNotEqual(load_id, 0, load)  # dot.png is the second image in the atlas
        self.assertEqual(load_id, preload_id, load)

    def test_load_refuses_a_literal_the_scene_does_not_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            write_project(project, SCRIPT.replace('= load("res://z.png")', '= load("res://missing.png")'))
            result = export(project)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("_ready call_gdscript_utility {'target': 'temp[", result.stdout)
        self.assertIn("'function': 'load'", result.stdout)
        self.assertIn('load("res://missing.png"): recurso que a cena não referencia. ' + LOAD_HINT, result.stdout)

    def test_load_refuses_a_variable_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            write_project(project, SCRIPT.replace(
                '\ttex_load = load("res://z.png")\n',
                '\tvar path := "res://z.png"\n\ttex_load = load(path)\n',
            ))
            result = export(project)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("'function': 'load'", result.stdout)
        self.assertIn("load() com caminho variável. " + LOAD_HINT, result.stdout)

    def test_math_methods_on_other_receivers_fail_in_the_check(self):
        # length/min/lerp passaram a existir em String/Array/Color (text.h, lists.h, math.h),
        # então não sobra chamada que o Godot aceite e o emissor recuse. Um método só de
        # Vector2 num valor dinâmico que não é Vector2 (o Godot só reclama ao rodar) é
        # pego pelo --check, que executa o app no host: falha 32 na primeira chamada.
        for value, call in (
            ('"abc"', "x.dot(1)"),
            ("[1, 2]", "x.direction_to(Vector2.RIGHT)"),
            ("Color.RED", "x.cross(Color.BLUE)"),
        ):
            with self.subTest(call=call), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp)
                write_project(project, "extends Control\n\nvar out := []\nvar x: Variant = %s\n\nfunc _ready() -> void:\n\tout.append(%s)\n" % (value, call))
                result = export(project)
            self.assertNotEqual(result.returncode, 0, call)
            self.assertIn("APP1 error 32", result.stdout, result.stdout[-800:])


@unittest.skipUnless(GDNC and GODOT, "Godot e GDNC necessários")
class AotMathReferenceTest(unittest.TestCase):
    def test_recorded_reference_is_the_installed_godot(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            write_project(project)
            self.assertEqual(godot_trace(project), REFERENCE)


class LoadFoldingTest(unittest.TestCase):
    """The emitter alone, on the 3D shape of the PinPal crash: a loaded sample reaches stream."""

    IR = """func _ready() -> void:
  L7 call_gdscript_utility target=temp[0]:Resource function=load args=[%s]
  L8 set_named target=self:AudioStreamPlayer3D name=stream source=temp[0]:Resource
"""
    PATH = "res://assets/sounds/hit.wav"

    @staticmethod
    def emit(argument, sounds):
        from types import SimpleNamespace

        from platforms.godot.aot import Project
        from platforms.godot.aot.ir import Emitter, Script

        project = SimpleNamespace(
            spatial=True, audio=True, frames=False, tweens=False, layout=False,
            methods=set(), functions=set(), scenes={}, ids={}, gradients={}, keys={}, props={},
            data={"sounds": {LoadFoldingTest.PATH: {"id": 3}} if sounds else {}, "textures": {}},
        )
        project.prop = lambda name: project.props.setdefault(name, len(project.props) + 1)
        project.key = lambda name: project.keys.setdefault(name, len(project.keys) + 1)
        project.literal = lambda value: Project.literal(project, value)
        project.known_resource = lambda path: Project.known_resource(project, path)
        script = Script("res://pin.gd", LoadFoldingTest.IR % argument)
        return Emitter(project, script, script.functions[0]).emit()

    def test_a_scene_sample_lowers_to_the_sound_stream(self):
        code = self.emit(f'const[0]="{self.PATH}":String', sounds=True)
        self.assertIn("V{SOUND_STREAM,3}", code)
        self.assertNotIn("M_load", code)

    def test_a_sample_outside_the_scene_fails_the_export(self):
        with self.assertRaises(ValueError) as caught:
            self.emit(f'const[0]="{self.PATH}":String', sounds=False)
        self.assertIn(f'load("{self.PATH}"): recurso que a cena não referencia. ' + LOAD_HINT, str(caught.exception))

    def test_a_variable_path_fails_the_export(self):
        with self.assertRaises(ValueError) as caught:
            self.emit("local[3]:String", sounds=True)
        self.assertIn("load() com caminho variável. " + LOAD_HINT, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
