r"""APP1: métodos de String com paridade contra o Godot 4.8 (GDNC, g++ e text.h).

O perfil APP1 só tinha to_lower e str(); este teste fecha os métodos de String
de TEXT_METHODS (ir.py). O mesmo script de cena 2D roda no Godot headless como
oráculo e no C++ gerado (g++ com ASan/UBSan a partir do C3D_AOT_INSPECT); o
teste compara valor a valor. Strings viajam no traço escapadas (\s, \t, \n)
para não quebrar a separação por espaços; reais em hex float32 com tolerância
de ULPs porque o Godot calcula em double. Semânticas medidas no 4.8 que o
teste trava: find/rfind dobram from negativo como len - agulha + from + 1;
substr com from negativo ou len que não é -1 nem positiva dá vazio; to_int
acumula dígitos até o primeiro ponto ("0x1F" -> 1, "1e3" -> 13); to_float é
um strtod próprio ("1e" -> 1.0, "inf" -> 0.0); split("") divide por caractere;
format() não tem especificadores printf ("{:d}" fica literal) e o placeholder
padrão é "{_}". "".is_empty() não entra no roteiro porque o case M_is_empty de
runtime.h ainda intercepta receptores String (o teste chama textCall direto).

    GDNC=... .venv/bin/python -m unittest tests.godot_aot_text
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
from platforms.godot.aot.ir import TEXT_METHODS  # noqa: E402

AOT = ROOT / "platforms/godot/aot"
SDK = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
GDNC = os.environ.get("GDNC") or shutil.which("gdnc")
GODOT = os.environ.get("GODOT") or shutil.which("godot")

# The same script runs in Godot (oracle) and in the generated C++. Strings,
# tabs and newlines may appear inside results, so the trace escapes them.
SCRIPT = """extends Control

var out := []

func _ready() -> void:
\tvar s := "Hello,World,He"
\tout.append(s.length())
\tout.append("".length())
\tout.append(s.substr(2, 5))
\tout.append(s.substr(7))
\tout.append(s.substr(2, -1))
\tout.append(s.substr(2, -3))
\tout.append(s.substr(100))
\tout.append(s.substr(14))
\tout.append(s.substr(-3, 2))
\tout.append(s.substr(7, 100))
\tout.append(s.begins_with("Hell"))
\tout.append(s.begins_with("hell"))
\tout.append(s.begins_with(""))
\tout.append("He".begins_with("Hello"))
\tout.append(s.ends_with("He"))
\tout.append(s.ends_with("he"))
\tout.append(s.ends_with(""))
\tout.append("He".ends_with("Hello"))
\tout.append(s.contains("World"))
\tout.append("Abc".contains("bc"))
\tout.append("Abc".contains(""))
\tout.append(s.find("He"))
\tout.append(s.find("He", 1))
\tout.append(s.find("He", 12))
\tout.append(s.find("xyz"))
\tout.append(s.find(""))
\tout.append(s.find("He", -1))
\tout.append(s.find("l", -1))
\tout.append(s.find("He", 20))
\tout.append(s.find("He", 14))
\tout.append(s.rfind("He"))
\tout.append(s.rfind("He", 10))
\tout.append(s.rfind("He", 0))
\tout.append(s.rfind("xyz"))
\tout.append(s.rfind("He", -1))
\tout.append("abcabc".rfind("bc", -3))
\tout.append("abcabc".rfind("bc", -5))
\tout.append("abc".rfind("b", 10))
\tout.append("a,b,a,b,a".count("a"))
\tout.append("aaa".count("aa"))
\tout.append("a,b,a,b,a".count("a", 2))
\tout.append("a,b,a,b,a".count("a", 0, 4))
\tout.append("abc".count(""))
\tout.append("abc".count("z"))
\tout.append("a,b,a".count("a", -1))
\tout.append("a,b,a".count("a", 2, 2))
\tout.append("a,b,a".count("a", 0, 100))
\tout.append("aaaa".count("aa", 1))
\tout.append("a,b,a".replace(",", "-"))
\tout.append("abc".replace("", "X"))
\tout.append("abc".replace("b", ""))
\tout.append("aaa".replace("aa", "b"))
\tout.append("banana".replace("an", "AN"))
\tout.append("aaa".replace("a", "aa"))
\tout.append("aBc1".to_upper())
\tout.append("AbC1".to_lower())
\tout.append("  ab\\t\\n ".strip_edges())
\tout.append("  ab\\t\\n ".strip_edges(true, false))
\tout.append("  ab\\t\\n ".strip_edges(false, true))
\tout.append("  ab\\t\\n ".strip_edges(false, false))
\tout.append("\\t\\ta\\t".strip_edges())
\tout.append("xxabxx".lstrip("x"))
\tout.append("xxxx".lstrip("x"))
\tout.append(" \\t a".lstrip(" \\t"))
\tout.append("abc".lstrip(""))
\tout.append("xxabxx".rstrip("x"))
\tout.append("a \\t ".rstrip(" \\t"))
\tout.append("abc".rstrip(""))
\tout.append("12abc".to_int())
\tout.append(" 7".to_int())
\tout.append("0x1F".to_int())
\tout.append("1e3".to_int())
\tout.append("-3.9".to_int())
\tout.append("".to_int())
\tout.append("7.9".to_int())
\tout.append("+5".to_int())
\tout.append("-".to_int())
\tout.append("  -12 ".to_int())
\tout.append("1a2b3".to_int())
\tout.append("1.2.3".to_int())
\tout.append("-+5".to_int())
\tout.append("--5".to_int())
\tout.append("1e3".to_float())
\tout.append("-3.9".to_float())
\tout.append("12abc".to_float())
\tout.append(" 2.5".to_float())
\tout.append("0x10".to_float())
\tout.append("".to_float())
\tout.append("2.5.6".to_float())
\tout.append("-2.5e-1".to_float())
\tout.append("42".to_float())
\tout.append(".5".to_float())
\tout.append("1E+2".to_float())
\tout.append("1e".to_float())
\tout.append("inf".to_float())
\tout.append("nan".to_float())
\tout.append("\\t2.5".to_float())
\tout.append("1.".to_float())
\tout.append("5".pad_zeros(3))
\tout.append("-5".pad_zeros(4))
\tout.append("1234".pad_zeros(3))
\tout.append("5".pad_zeros(0))
\tout.append("1.5".pad_zeros(5))
\tout.append("".pad_zeros(3))
\tout.append("5".pad_zeros(-3))
\tout.append("abc".pad_zeros(3))
\tout.append(".5".pad_zeros(3))
\tout.append("-1.5".pad_zeros(5))
\tout.append("1.2.3".pad_zeros(5))
\tout.append("ab".repeat(3))
\tout.append("ab".repeat(0))
\tout.append("".repeat(5))
\tout.append("abc".reverse())
\tout.append("".reverse())
\tout.append("a,b".reverse())
\tout.append("a,b,c".split(","))
\tout.append("a,,c".split(","))
\tout.append("a,,c".split(",", false))
\tout.append("abc".split(""))
\tout.append("abc".split("", false))
\tout.append("".split(","))
\tout.append("".split(",", false))
\tout.append(",".split(","))
\tout.append("a,".split(","))
\tout.append("a,".split(",", false))
\tout.append("a,b,c,d".split(",", true, 2))
\tout.append("aXXbXXc".split("XX"))
\tout.append("abXX".split("XX"))
\tout.append("-".join(["a", "b"]))
\tout.append("-".join([1, 2]))
\tout.append("-".join([]))
\tout.append("-".join(["x"]))
\tout.append("-".join([true, false]))
\tout.append("a,b,c".get_slice(",", 1))
\tout.append("a,b,c".get_slice(",", 2))
\tout.append("a,b,c".get_slice(",", 3))
\tout.append("a,b,c".get_slice(",", -1))
\tout.append("abc".get_slice("", 0))
\tout.append("".get_slice(",", 0))
\tout.append(",a,".get_slice(",", 0))
\tout.append(",a,".get_slice(",", 1))
\tout.append(",a,".get_slice(",", 2))
\tout.append("aXXbXXc".get_slice("XX", 1))
\tout.append("aXXb".get_slice("XX", 2))
\tout.append("a,b,c".get_slice_count(","))
\tout.append("abc".get_slice_count(","))
\tout.append("abc".get_slice_count(""))
\tout.append("".get_slice_count(","))
\tout.append(",a,".get_slice_count(","))
\tout.append("aXXbXXc".get_slice_count("XX"))
\tout.append("12".is_valid_int())
\tout.append(" 12".is_valid_int())
\tout.append("-12".is_valid_int())
\tout.append("0x1F".is_valid_int())
\tout.append("".is_valid_int())
\tout.append("1.5".is_valid_int())
\tout.append("12a".is_valid_int())
\tout.append("+12".is_valid_int())
\tout.append("+".is_valid_int())
\tout.append("1.5".is_valid_float())
\tout.append("42".is_valid_float())
\tout.append("1e3".is_valid_float())
\tout.append(" 1.5".is_valid_float())
\tout.append("".is_valid_float())
\tout.append("0x10".is_valid_float())
\tout.append("1.".is_valid_float())
\tout.append(".5".is_valid_float())
\tout.append("1e".is_valid_float())
\tout.append("1e+".is_valid_float())
\tout.append("1.2.3".is_valid_float())
\tout.append("-1.5".is_valid_float())
\tout.append("inf".is_valid_float())
\tout.append("{} e {}".format([1, 2]))
\tout.append("{0}-{1}".format(["x", 1]))
\tout.append("{nome}".format({"nome": "gol"}))
\tout.append("{:d}".format([65]))
\tout.append("{:f}".format([0.5]))
\tout.append("{} e {}".format([1, 2], "{}"))
\tout.append("a{_}b".format({"_": 9}))
\tout.append("{0}-{1}".format({"0": "x", "1": 2}))
\tout.append("{0} {0} {1}".format(["a", "b"]))
\tout.append("{0} {1} {2}".format([7, true, "s"]))
\tout.append("{0}".format([2.5]))
\tout.append("{0}".format([1.0]))
\tout.append("{5}".format(["x"]))
\tout.append("{2}".format([1, 2, 3]))
\tout.append("{true}".format({"true": 1}))
\tout.append("{}{}{}".format(["a", "b", "c"], "{}"))
\tout.append("".format([1]))
\tout.append("aBc".to_lower())
"""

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
static std::string esc(const char *s) {
    std::string out;
    for (const char *p = s; *p; ++p) {
        if (*p == ' ') out += "\\s";
        else if (*p == '\t') out += "\\t";
        else if (*p == '\n') out += "\\n";
        else if (*p == '\\') out += "\\\\";
        else out += *p;
    }
    return out;
}
static std::string show(V v) {
    char b[16];
    if (v.t == REAL) { hex32(b, v.x); return std::string("f:") + b; }
    if (v.t == INT) { sprintf(b, "%d", v.i); return std::string("i:") + b; }
    if (v.t == BOOL) return std::string("b:") + (v.i ? "1" : "0");
    if (v.t == STR) return std::string("s:") + esc(str(v));
    if (v.t == ARRAY) {
        std::string s = "a:[";
        for (int i = 0; i < length(v); ++i) {
            if (i) s += ',';
            s += show(at(v, i));
        }
        return s + "]";
    }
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
    V out = nodes[root].v[FIELD_out];
    std::string line;
    for (int i = 0; i < length(out); ++i) {
        if (i) line += ' ';
        line += show(at(out, i));
    }
    printf("TRACE %s\n", line.c_str());
    // "".is_empty() still hits the M_is_empty case of runtime.h before the
    // textCall default, so the header is probed directly here.
    printf("EMPTY b:%d b:%d\n", truth(textCall(text("abc"), M_is_empty, {})) ? 1 : 0,
           truth(textCall(text(""), M_is_empty, {})) ? 1 : 0);
    return 0;
}
"""

ORACLE = """extends SceneTree

func esc(x: String) -> String:
	return x.replace("\\\\", "\\\\\\\\").replace(" ", "\\\\s").replace("\\t", "\\\\t").replace("\\n", "\\\\n")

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
	if x is String:
		return "s:" + esc(x)
	if x is PackedStringArray:
		var parts := "a:["
		for i in x.size():
			if i:
				parts += ","
			parts += show(x[i])
		return parts + "]"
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

NO_TEXT_SCRIPT = """extends Control

var out := []

func _ready() -> void:
\tout.append(1 + 2)
\tout.append(3 * 4)
"""


def write_project(folder, script=SCRIPT):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.godot").write_text(
        'config_version=5\n\n[application]\nconfig/name="AotText"\nrun/main_scene="res://main.tscn"\n\n'
        "[display]\nwindow/size/viewport_width=1024\nwindow/size/viewport_height=600\n"
    )
    (folder / "main.tscn").write_text(
        '[gd_scene format=3]\n\n[ext_resource type="Script" path="res://main.gd" id="2"]\n\n'
        '[node name="Main" type="Control"]\noffset_right = 1024.0\noffset_bottom = 600.0\nscript = ExtResource("2")\n'
    )
    (folder / "main.gd").write_text(script)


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
    if kind != other or kind not in ("f", "i", "b", "s", "a"):
        return None
    if kind == "f":
        return ulp(a, b)
    return 0 if a == b else None


def godot_trace(project):
    local = project.parent / "godot"
    shutil.copytree(project, local, ignore=shutil.ignore_patterns(".godot"))
    (local / "oracle.gd").write_text(ORACLE)
    oracle = [GODOT, "--headless", "--path", local]
    subprocess.run([*oracle, "--import"], check=True, timeout=120, capture_output=True)
    run = subprocess.run([*oracle, "--script", "res://oracle.gd"], check=True, text=True,
                         capture_output=True, timeout=60)
    shutil.rmtree(local)
    (line,) = [s for s in run.stdout.splitlines() if s.startswith("TRACE ")]
    return line[6:].split()


@unittest.skipUnless(GDNC, "defina GDNC com o compilador Godot 4.8.stable.gdnc")
class AotTextTest(unittest.TestCase):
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
        host = cls.work / "inspect" / "text_replay.cpp"
        host.write_text(
            '#include "app.cpp"\n#include "host.cpp"\n'
            + f"#define FIELD_out {symbols['fields']['out']}\n"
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

    @classmethod
    def godot_expected(cls):
        if not hasattr(cls, "_godot"):
            cls._godot = godot_trace(cls.project)
        return cls._godot

    def test_every_text_method_has_a_runtime_case(self):
        cases = set(re.findall(r"case (M_\w+)", (AOT / "text.h").read_text()))
        self.assertEqual({f"M_{name}" for name in TEXT_METHODS} - cases, set())
        self.assertIn("#define WITH_TEXT 1", self.app.splitlines())

    @unittest.skipUnless(GODOT, "Godot headless necessario para o oraculo")
    def test_values_match_godot(self):
        (line,) = [s for s in self.trace.splitlines() if s.startswith("TRACE ")]
        actual = line[6:].split()
        expected = self.godot_expected()
        self.assertEqual(len(actual), len(expected), (len(actual), len(expected)))
        worst = 0
        for index, (got, want) in enumerate(zip(actual, expected)):
            gap = difference(got, want)
            self.assertIsNotNone(gap, f"out[{index}]: {got} != {want} (Godot)")
            self.assertLessEqual(gap, 8, f"out[{index}]: {got} está a {gap} ULPs de {want} (Godot)")
            worst = max(worst, gap)
        print(f"APP1 text == Godot em {len(actual)} valores, desvio máximo {worst} ULP")

    def test_is_empty_answers_from_the_header(self):
        # O case M_is_empty de runtime.h ainda roda antes do ramo de String;
        # text.h responde, e o cabeçalho fica pronto para o roteamento.
        (line,) = [s for s in self.trace.splitlines() if s.startswith("EMPTY ")]
        self.assertEqual(line.split()[1:], ["b:0", "b:1"], line)


@unittest.skipUnless(GDNC, "defina GDNC com o compilador Godot 4.8.stable.gdnc")
class TextGateTest(unittest.TestCase):
    def test_with_text_gates_on_the_string_methods_used(self):
        # Um projeto sem nenhum método de String não paga o text.h; um com
        # qualquer chamada define WITH_TEXT 1.
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            write_project(project, NO_TEXT_SCRIPT)
            result = export(project, out=Path(tmp) / "no_text")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("C3D 2D OK", result.stdout)
            self.assertIn("#define WITH_TEXT 0", (Path(tmp) / "no_text" / "app.cpp").read_text().splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            write_project(project)
            result = export(project, out=Path(tmp) / "with_text")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("#define WITH_TEXT 1", (Path(tmp) / "with_text" / "app.cpp").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
