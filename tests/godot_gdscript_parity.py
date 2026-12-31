"""Paridade do tradutor 3D (gdscript.py) com o GDScript 4: enums, constantes, match, in e funcoes.

Sem o Godot instalado, os valores esperados vem da lista fixa lida do Godot 4.8. Com ele, o
mesmo script roda no Godot headless (oraculo) e no binario C++ compilado no host.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.gdscript import CLASS_ENUMS, GLOBAL_CONSTANTS, compile_scene, compile_script  # noqa: E402

GODOT = shutil.which("godot")
TRIANGLE = dict(points=[[0, 0, 0], [0, 1, 0], [0, 0, 1]], indices=[0, 1, 2], double=False, glow=False, color=0xff0000)
OBJ = dict(path="Tri", surfaces=[TRIANGLE], at=[0, 1, 0])
LABEL = dict(path="HUD/X/A", kind="Label", color=0xffffffff, rect=[0, 0, 120, 60], size=16, align=0, valign=1,
             text="Olá", visible=True)
PROCESS = "func _process(_d: float) -> void:\n\tpass\n"
DECLARATIONS = """enum Estado {PARADO, ANDANDO, CORRENDO = 5, PULANDO}
enum {TAM = 3, DOBRO}
const PASSOS := 6
"""
FUNCS = """func classe(k: int) -> int:
	match k:
		Estado.PARADO, Estado.ANDANDO:
			return 1
		Estado.CORRENDO, TAM:
			return 2
		PASSOS:
			return 3
		-1:
			return 4
		KEY_A - 60:
			return 5
		_:
			return 0

func soma() -> int:
	var total := 0
	for i in range(TAM, PASSOS):
		total += i
	return total

func misto(a: Vector3, b: Vector3, t: float) -> Vector3:
	return lerp(a, b, t)
"""
# (tipo, expressao GDScript) avaliada nos dois lados.
EXPRESSIONS = [
    ("int", "Estado.PARADO"), ("int", "Estado.ANDANDO"), ("int", "Estado.CORRENDO"), ("int", "Estado.PULANDO"),
    ("int", "TAM"), ("int", "DOBRO"),
    ("int", "KEY_A * 2 + MOUSE_BUTTON_LEFT"),
    ("int", "TYPE_INT + OK + Node.PROCESS_MODE_PAUSABLE + Vector3.AXIS_Z + Tween.TRANS_SINE + Object.CONNECT_ONE_SHOT"),
    ("float", "sqrt(4.0)"), ("float", "round(-2.5)"), ("float", "round(2.5)"), ("float", "round(-2.4)"),
    ("int", "roundi(2.5) + roundi(3.5) + roundi(-2.5)"), ("int", "floori(-2.1) + ceili(2.1)"),
    ("float", "deg_to_rad(90.0)"), ("float", "rad_to_deg(PI)"),
    ("int", "1 if is_zero_approx(1e-6) else 0"), ("int", "1 if is_zero_approx(1e-4) else 0"),
    ("int", "1 if is_equal_approx(1.0, 1.000001) else 0"), ("int", "1 if is_equal_approx(1.0, 1.00002) else 0"),
    ("int", "1 if is_equal_approx(1000.0, 1000.001) else 0"), ("int", "1 if is_equal_approx(1000.0, 1000.02) else 0"),
    ("int", "1 if 1 in [0, 1, 2] else 0"), ("int", "1 if 3 in [0, 1, 2] else 0"), ("int", "1 if 3 not in [0, 1, 2] else 0"),
    ("float", "abs(-2.5) + absi(-3)"), ("float", "sign(-2.0) + signf(3.0) + signi(-4) + sign(-5)"),
    ("float", "floor(-2.7) + ceil(2.1)"), ("int", "int(2.7) + int(-2.7)"), ("float", "float(3) + float(true)"),
    ("float", "clamp(5, 0, 3) + clampf(0.5, 0.0, 1.0)"),
    ("float", "min(3, 2) + minf(3.0, 2.0) + max(3, 2) + maxf(3.0, 2.0)"),
    ("float", "lerp(1, 2, 0.5) + lerpf(0.0, 4.0, 0.25)"), ("float", "misto(Vector3(0, 0, 0), Vector3(2, 0, 0), 0.5).length()"),
    ("int", "classe(-1)"), ("int", "classe(0)"), ("int", "classe(1)"), ("int", "classe(3)"), ("int", "classe(5)"),
    ("int", "classe(6)"), ("int", "classe(7)"), ("int", "soma()"), ("int", "PASSOS"),
]
# Lido do Godot 4.8 stable com o oraculo deste arquivo; inteiros exatos, floats com tolerancia.
EXPECTED = [0, 1, 5, 6, 3, 4, 131, 10, 2.0, -3.0, 3.0, -2.0, 4, 0, 1.5707963267949, 180.0, 1, 0, 1, 0, 1, 0, 1, 0, 1,
            5.5, -2.0, 0.0, 0, 4.0, 3.5, 10.0, 2.5, 1.0, 4, 1, 1, 2, 2, 3, 0, 12, 6]
# (fonte depois de extends, compila no Godot 4.8)
ENUM_SOURCES = [
    ("enum Estado {PARADO, ANDANDO, CORRENDO = 5, PULANDO}\nconst X := Estado.PULANDO\n", True),
    ("enum Estado {PARADO, ANDANDO,}\nconst X := Estado.ANDANDO\n", True),
    ("enum E {A = -2, B}\nconst X := B\n", False),
    ("enum E {A = -2, B}\nconst X := E.B\n", True),
    ("enum {A, B = 3, C}\nconst X := C\n", True),
    ("enum E {\n\tA,\n\tB = 2,\n\tC\n}\nconst X := E.C\n", True),
    ("const K := 4\nenum E {A = K, B, C = A + 10}\nconst X := E.C\n", True),
    ("enum E {A = K}\nconst K := 4\n", True),
    ("enum E {A, A}\n", False),
    ("const A := 1\nenum {A, B}\n", False),
    ("enum E {A}\nconst E := 1\n", False),
    ("const A := 1\nenum E {A}\nconst X := A\n", True),
    ("var e: E = E.A\nenum E {A, B}\n", True),
    ("@export var e: E = 0\nenum E {A, B}\n", True),
    ("const A := B\nconst B := A\n", False),
]


def script(source, params=None, **extra):
    return dict(OBJ, script=dict(file="res://p.gd", params=params or {}, source=source), **extra)


def parity_source():
    fields = "".join(f"var r{i} := {'0' if kind == 'int' else '0.0'}\n" for i, (kind, _) in enumerate(EXPRESSIONS))
    body = "".join(f"\tr{i} = {expr}\n" for i, (_, expr) in enumerate(EXPRESSIONS))
    return "extends MeshInstance3D\n" + DECLARATIONS + fields + "\n" + FUNCS + "\nfunc _ready() -> void:\n" + body


def oracle_source():
    lines = "\n".join(f"\tout.append({expr})" for _, expr in EXPRESSIONS)
    return ("extends SceneTree\n\n" + DECLARATIONS + "\n" + FUNCS
            + "\nfunc _initialize() -> void:\n\tvar out := []\n" + lines
            + '\n\tprint("PARITY ", JSON.stringify(out))\n\tquit()\n')


class GDScriptParityTest(unittest.TestCase):
    def oracle(self, source, files=None, strict=True):
        """Roda um script no Godot headless num projeto vazio e devolve a saida."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "project.godot").write_text('config_version=5\n[application]\nconfig/name="parity"\n'
                                                'config/features=PackedStringArray("4.8")\n')
            (path / "oracle.gd").write_text(source)
            for name, text in (files or {}).items():
                (path / name).write_text(text)
            out = subprocess.run([GODOT, "--headless", "--path", path, "-s", "oracle.gd"], cwd=path,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
        if strict:
            self.assertNotIn("ERROR", out.stdout, out.stdout)
        return out.stdout

    def native(self, code, body):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "behaviors.inc").write_text(code)
            (path / "test.cpp").write_text("""
#define C3D_PREVIEW
#include "platforms/godot/core.cpp"
#include <cassert>
""" + body)
            subprocess.run(["c++", "-std=c++17", "-I", ROOT, "-I", path, path / "test.cpp", "-o", path / "run"],
                           check=True)
            subprocess.run([path / "run"], check=True, cwd=path)

    def test_values_match_godot(self):
        expected = EXPECTED
        if GODOT:
            expected = json.loads(re.search(r"^PARITY (.*)$", self.oracle(oracle_source()), re.M)[1])
            self.assertEqual([type(v) for v in expected], [float if k == "float" else int for k, _ in EXPRESSIONS])
            self.assertEqual([v for v in expected if type(v) is int], [v for v in EXPECTED if type(v) is int])
            for (kind, _), a, b in zip(EXPRESSIONS, expected, EXPECTED):
                if kind == "float":
                    self.assertAlmostEqual(a, b, delta=abs(b) * 1e-5 + 1e-6)
        checks = []
        for i, (kind, _) in enumerate(EXPRESSIONS):
            field = f"state(host.memory.data()).scripts.n0v{i}"
            if kind == "int":
                checks.append(f"    assert({field} == {int(expected[i])}ll);")
            else:
                limit = f"1e-5f * c3d::max(1.0f, c3d::size({expected[i]!r}f))"
                checks.append(f"    assert(c3d::size({field} - {expected[i]!r}f) <= {limit});")
        code = compile_script(script(parity_source()), 0)
        self.assertIn("[[maybe_unused]] const int64_t n0c2 = int64_t(5);", code)  # Estado.CORRENDO
        self.assertIn("[[maybe_unused]] const int64_t n0c4 = int64_t(3);", code)  # TAM do enum anonimo
        self.assertIn("int64_t v", code)  # o sujeito do match vira uma variavel
        self.assertIn("} else {", code)
        self.assertIn("||", code)  # in vira comparacoes
        self.assertIn("for (int64_t i", code)  # range com constantes
        self.native(code, "int main() {\n    Host host(8, 8);\n    assert(core_step(host.memory.data(), 20, 0));\n"
                          + "\n".join(checks) + "\n}\n")

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_constant_tables_match_godot(self):
        names = [*GLOBAL_CONSTANTS, *(f"{c}.{k}" for c, members in CLASS_ENUMS.items() for k in members)]
        source = ("extends SceneTree\n\n\nfunc _initialize() -> void:\n\tprint(\"CONSTS \", JSON.stringify(["
                  + ", ".join(names) + "]))\n\tquit()\n")
        actual = json.loads(re.search(r"^CONSTS (.*)$", self.oracle(source), re.M)[1])
        expected = [*GLOBAL_CONSTANTS.values(), *(v for members in CLASS_ENUMS.values() for v in members.values())]
        self.assertEqual(len(actual), len(expected))
        self.assertEqual([n for n, a, e in zip(names, actual, expected) if a != e], [])

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_enum_sources_agree_with_godot(self):
        bodies = [body + "func f() -> void:\n\tpass\n" for body, _ in ENUM_SOURCES]
        files = {f"e{i}.gd": "extends RefCounted\n" + body for i, body in enumerate(bodies)}
        oracle = (f"extends SceneTree\n\n\nfunc _initialize() -> void:\n\tvar r := []\n\tfor i in {len(bodies)}:\n"
                  "\t\tvar s := GDScript.new()\n"
                  "\t\ts.source_code = FileAccess.get_file_as_string(\"res://e\" + str(i) + \".gd\")\n"
                  "\t\tr.append(s.reload() == OK)\n\tprint(\"ENUMS \", JSON.stringify(r))\n\tquit()\n")
        godot = json.loads(re.search(r"^ENUMS (.*)$", self.oracle(oracle, files, strict=False), re.M)[1])
        self.assertEqual(godot, [ok for _, ok in ENUM_SOURCES])
        for body, ok in zip(bodies, godot):
            params = {"e": 0} if "@export var e" in body else None
            with self.subTest(body=body):
                if ok:
                    compile_script(script("extends MeshInstance3D\n" + body, params), 0)
                else:
                    with self.assertRaises(ValueError):
                        compile_script(script("extends MeshInstance3D\n" + body, params), 0)

    def test_syntax_normalizations(self):
        source = '''class_name Girador
@tool
@icon("res://icon.svg")
extends MeshInstance3D
"""
Doc da classe com # e func falsos:
func falso() -> void:
	position.x = 1
"""
## Doc de linha.
@export_group "Movimento"
@export_subgroup("Ritmo")
@export_category("Geral")
@export_enum("Lento", "Rapido") var modo: int = 0
@onready var aviso: Label = $A
enum Estado {PARADO, ANDANDO}
var fase := Estado.PARADO


func dobro(x: float) -> float:
	"""Docstring da funcao com 'aspas' e # hash."""
	return x * 2.0


func _ready() -> void:
	aviso.text = "Cesta #1"
	self.fase = Estado.ANDANDO
'''
        code = compile_scene([script(source, {"modo": 1}, path="HUD/X")], dict(hud=[LABEL]))
        self.assertNotIn("Girador", code)
        self.assertNotIn("falso", code)
        self.assertIn("int64_t(1)", code)  # modo do Inspector
        self.assertIn("vars.text0 != 1", code)  # o # dentro da string nao corta o rotulo
        self.assertIn("n0c1", code)  # Estado.ANDANDO
        self.assertIn("auto n0f0", code)  # dobro; _ready vem depois
        # O rotulo exige o overlay do build completo; o binario usa o script sem ele.
        plain = source.replace("@onready var aviso: Label = $A\n", "").replace('\taviso.text = "Cesta #1"\n', "")
        self.native(compile_script(script(plain, {"modo": 1}), 0), """
int main() {
    Host host(8, 8);
    assert(core_step(host.memory.data(), 20, 0));
    auto& s = state(host.memory.data());
    assert(s.scripts.n0v0 == 1 && s.scripts.n0v1 == 1);
}
""")

    def test_match_nested_evaluates_subject_once(self):
        source = """extends MeshInstance3D
var visitas := 0


func alvo() -> int:
	return 2


func _ready() -> void:
	for i in 2:
		match alvo():
			1:
				pass
			2:
				match i:
					0, 1:
						visitas += 1
					_:
						pass
			_:
				pass
"""
        code = compile_script(script(source), 0)
        self.assertEqual(code.count(" n0f0();"), 1)  # uma chamada por iteracao, nao uma por ramo
        self.native(code, """
int main() {
    Host host(8, 8);
    assert(core_step(host.memory.data(), 20, 0));
    assert(state(host.memory.data()).scripts.n0v0 == 2);
}
""")

    def test_rejections(self):
        cases = [
            ("enum E {A, A}\n", "membro de enum invalido"),
            ("const A := 1\nenum {A, B}\n", "nome repetido"),
            ("enum E {A}\nconst E := 1\n", "nome repetido"),
            ("const A := B\nconst B := A\n", "circular"),
            ("enum E {A, B}\nfunc f() -> int:\n\treturn E.AUSENTE\n", "membro ausente"),
            ("enum E {A, B}\nfunc f() -> int:\n\treturn E\n", "expressao nao suportada: E"),
            ("enum E {A, B}\nfunc f() -> int:\n\treturn A\n", "expressao nao suportada: A"),
            ("var x: NaoExiste = 1\n", "use float, int, bool"),
            ("func f(k: int) -> void:\n\tmatch k:\n\t\t_:\n\t\t\tpass\n", "use _ sozinho"),
            ("func f(k: int) -> void:\n\tmatch k:\n\t\t_:\n\t\t\tpass\n\t\t1:\n\t\t\tpass\n", "use _ sozinho"),
            ("func f(k: int) -> void:\n\tmatch k:\n\t\t[var x]:\n\t\t\tpass\n", "expressoes simples"),
            ("func f(k: int) -> void:\n\tmatch k:\n\t\t[1, 2]:\n\t\t\tpass\n", "expressoes simples"),
            ("match 1:\n\t1:\n\t\tpass\n", "use match dentro de funcoes"),
            ("func f(k: int) -> bool:\n\treturn k in [1.0]\n", "mesmo tipo"),
            ("func f(k: int) -> bool:\n\treturn k in []\n", "lista literal"),
            ("var xs := 1\nfunc f(k: int) -> bool:\n\treturn k in xs\n", "lista literal"),
            ("func f(n: int) -> void:\n\tfor i in range(n):\n\t\tpass\n", "constantes no laco"),
            ("func f() -> int:\n\treturn int(Vector3.ZERO)\n", "requer um numero"),
            ("func f(a: float) -> float:\n\treturn sqrt(a, a)\n", "sqrt requer 1 argumentos"),
            ("func f(a: int, b: float) -> float:\n\treturn min(a, b)\n", "mesmo tipo"),
            ("func g() -> int:\n\treturn 1\nfunc f() -> int:\n\treturn absi(g())\n", "use variaveis nos argumentos"),
            ("func f() -> int:\n\treturn BUTTON_LEFT\n", "expressao nao suportada: BUTTON_LEFT"),
            ("func f() -> int:\n\treturn ERR_OK\n", "expressao nao suportada: ERR_OK"),
            ("var __c3d_x := 1\n", "reservado"),
            ("func f() -> void:\n\t\"\"\"\n\tsem fim\n", "sem fechamento"),
        ]
        for body, message in cases:
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, message):
                compile_script(script("extends MeshInstance3D\n" + body + PROCESS), 0)

    def test_script_method_wins_over_builtin(self):
        source = """extends MeshInstance3D
var resultado := 0.0


func round(x: float) -> float:
	return 0.5


func _ready() -> void:
	resultado = round(9.9)
"""
        code = compile_script(script(source), 0)
        self.assertIn("n0f0((9.9f))", code)
        self.native(code, """
int main() {
    Host host(8, 8);
    assert(core_step(host.memory.data(), 20, 0));
    assert(state(host.memory.data()).scripts.n0v0 == 0.5f);
}
""")


if __name__ == "__main__":
    unittest.main()
