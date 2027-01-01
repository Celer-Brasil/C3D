"""APP1 2D: métodos de Array e Dictionary pelo caminho real (GDNC, g++ e os headers do APP1).

lists.h completa o perfil APP1 com map/reduce/sort/sort_custom/find/rfind/has/
max/min/back/front/pop_front/pop_at/insert/remove_at/fill/reverse/pick_random
(Array) e has/keys/values/find_key/get_or_add/merge/has_all (Dictionary). O teste
exporta uma cena 2D cujo script usa cada método, roda o C++ gerado no host e
compara valor a valor com o Godot 4.8 (o mesmo script roda no Godot como oráculo;
arrays e dicionários são formatados elemento a elemento e floats em hex float32).
Chamadas fora do intervalo produzem registro de erro no Godot sem interromper o
script, então ficam na linha EDGE com os erros conhecidos filtrados no oráculo.
Um segundo projeto mínimo prova que WITH_LISTS só liga quando um método é usado.

    GDNC=... .venv/bin/python -m unittest tests.godot_aot_lists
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
from platforms.godot.aot.ir import LIST_METHODS  # noqa: E402

AOT = ROOT / "platforms/godot/aot"
SDK = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
GDNC = os.environ.get("GDNC") or shutil.which("gdnc")
GODOT = os.environ.get("GODOT") or shutil.which("godot")

# The same script runs in Godot (oracle) and in the generated C++. Lambdas and
# named methods (double, less_than, descending) cover the two callable shapes.
SCRIPT = """extends Control

var out := []
var edge := []

func less_than(a: int, b: int) -> bool:
\treturn a < b

func descending(a: int, b: int) -> bool:
\treturn a > b

func double(x: int) -> int:
\treturn x * 2

func _ready() -> void:
\tvar base: Array = [3, 1, 2]
\tvar escala := 4
\tout.append(base.map(func(x): return x * 2))
\tout.append(base.map(double))
\tout.append(base.map(func(x): return x * escala))
\tout.append(base)
\tout.append(base.reduce(func(acc, x): return acc * 10 + x, 0))
\tout.append(base.reduce(func(acc, x): return acc * 10 + x))
\tout.append(base.reduce(func(acc, x): return acc + x, 10))
\tout.append([].reduce(func(acc, x): return acc + x, 7))
\tout.append([].reduce(func(acc, x): return acc + x))
\tvar words: Array = ["a", "b"]
\tout.append(words.reduce(func(acc, x): return acc + x, ""))
\tout.append([1].reduce(func(acc, x): return acc + x))
\tvar s1: Array = [3, 1, 2]
\ts1.sort()
\tout.append(s1)
\tvar s2: Array = ["pear", "Apple", "apple", "Banana", "banana"]
\ts2.sort()
\tout.append(s2)
\tvar s3: Array = [2.5, 1, 3.0, 0]
\ts3.sort()
\tout.append(s3)
\tvar s4: Array = [2, "b", 1, "a"]
\ts4.sort()
\tout.append(s4)
\tvar s5: Array = [true, false, 1, 0]
\ts5.sort()
\tout.append(s5)
\tvar s6: Array = [2.0, 2, 1]
\ts6.sort()
\tout.append(s6)
\tvar sc: Array = [[2, "a"], [1, "b"], [2, "c"], [1, "d"]]
\tsc.sort_custom(func(u, v): return u[0] < v[0])
\tout.append(sc)
\tvar sc2: Array = [[2, "a"], [1, "b"], [2, "c"], [1, "d"]]
\tsc2.sort_custom(func(u, v): return u[0] > v[0])
\tout.append(sc2)
\tvar sc3: Array = [5, 3, 4, 1, 2]
\tsc3.sort_custom(less_than)
\tout.append(sc3)
\tvar sc4: Array = [5, 3, 4, 1, 2]
\tsc4.sort_custom(descending)
\tout.append(sc4)
\tvar f: Array = [3, 1, 4, 1, 5]
\tout.append(f.find(1))
\tout.append(f.find(1, 2))
\tout.append(f.find(1, -2))
\tout.append(f.find(9))
\tout.append([].find(9))
\tout.append(f.rfind(1))
\tout.append(f.rfind(1, 2))
\tout.append(f.rfind(1, -3))
\tout.append(f.rfind(9))
\tout.append(f.has(4))
\tout.append(f.has(9))
\tout.append([2].has(2.0))
\tout.append([].max())
\tout.append([].min())
\tout.append([5].max())
\tout.append(f.max())
\tout.append(f.min())
\tout.append([1, 2.5].max())
\tout.append([2.5, 1].min())
\tout.append(["apple", "banana", "Apple"].max())
\tout.append(["apple", "banana", "Apple"].min())
\tout.append([3, "b"].max())
\tout.append(["b", 3].max())
\tout.append([true, 2].max())
\tout.append([true, false].max())
\tout.append([1.0, 1].max())
\tout.append(f.back())
\tout.append(f.front())
\tout.append(f.pop_front())
\tout.append(f)
\tout.append(f.pop_at(1))
\tout.append(f.pop_at(-1))
\tout.append(f)
\tvar i1: Array = [1, 2, 3]
\tout.append(i1.insert(1, 9))
\tout.append(i1)
\tvar i2: Array = [1, 2, 3]
\tout.append(i2.insert(-1, 9))
\tout.append(i2)
\tvar i3: Array = [1, 2, 3]
\ti3.remove_at(1)
\tout.append(i3)
\tvar i4: Array = [1, 2, 3]
\ti4.remove_at(-2)
\tout.append(i4)
\tvar i5: Array = [1, 2, 3]
\ti5.fill(7)
\tout.append(i5)
\tvar i6: Array = []
\ti6.fill(7)
\tout.append(i6)
\tvar i7: Array = [1, 2, 3]
\ti7.reverse()
\tout.append(i7)
\tvar i8: Array = []
\ti8.reverse()
\tout.append(i8)
\tvar d1: Dictionary = {"a": 1, "b": 2}
\tout.append(d1.has("a"))
\tout.append(d1.has("z"))
\tout.append(d1.keys())
\tout.append(d1.values())
\tout.append(d1.find_key(2))
\tout.append(d1.find_key(9))
\tout.append(d1.get_or_add("b", 99))
\tout.append(d1.keys())
\tvar d2: Dictionary = {"x": 1}
\tout.append(d2.get_or_add("y", 5))
\tout.append(d2.keys())
\tvar d3: Dictionary = {"a": 1, "b": 2}
\tvar d4: Dictionary = {"a": 10, "c": 3}
\td3.merge(d4)
\tout.append(d3.keys())
\tout.append(d3.values())
\tvar d5: Dictionary = {"a": 1, "b": 2}
\tvar d6: Dictionary = {"a": 10, "c": 3}
\td5.merge(d6, true)
\tout.append(d5.keys())
\tout.append(d5.values())
\tvar d7: Dictionary = {}
\tvar d8: Dictionary = {"a": 1}
\td7.merge(d8)
\td7.merge(d8)
\tout.append(d7.keys())
\tout.append({"a": 1, "b": 2}.has_all(["a", "b"]))
\tout.append({"a": 1}.has_all(["a", "z"]))
\tout.append({"a": 1}.has_all([]))
\tvar d9: Dictionary = {}
\tout.append(d9.keys())
\tout.append(d9.values())
\tvar pr: Array = [4, 8, 15]
\tout.append(pr.has(pr.pick_random()))
\tedge.append([].back())
\tedge.append([].front())
\tedge.append([1].pop_at(5))
\tedge.append([1].pop_at(-2))
\tedge.append([1, 2].pop_at(0))
\tvar er: Array = [1]
\tedge.append(er.insert(9, 9))
\tedge.append(er)
\tvar er2: Array = [1, 2, 3]
\tedge.append(er2.insert(-9, 9))
\tedge.append(er2)
"""

# Godot 4.8.stable, one entry per appended value above, in the driver's format:
# i:<int>, b:<0|1>, f:<float32 bytes>, s:<text>, a:<items>, d:<k=v pairs>, ? nil.
REFERENCE_TRACE = """
a:i:6,i:2,i:4 a:i:6,i:2,i:4 a:i:12,i:4,i:8 a:i:3,i:1,i:2 i:312 i:312 i:16 i:7 ?
s:ab i:1 a:i:1,i:2,i:3 a:s:Apple,s:Banana,s:apple,s:banana,s:pear
a:i:0,i:1,f:00002040,f:00004040 a:i:1,i:2,s:a,s:b a:b:0,b:1,i:0,i:1 a:i:1,f:00000040,i:2
a:a:i:1,s:b,a:i:1,s:d,a:i:2,s:a,a:i:2,s:c a:a:i:2,s:a,a:i:2,s:c,a:i:1,s:b,a:i:1,s:d
a:i:1,i:2,i:3,i:4,i:5 a:i:5,i:4,i:3,i:2,i:1 i:1 i:3 i:-1 i:-1 i:-1 i:3 i:1 i:1 i:-1
b:1 b:0 b:0 ? ? i:5 i:5 i:1 f:00002040 i:1 s:banana s:Apple ? ? ? b:1 f:0000803f
i:5 i:3 i:3 a:i:1,i:1 i:4 i:5 a:i:1,i:1 i:0 a:i:1,i:9,i:2,i:3 i:0 a:i:1,i:2,i:9,i:3
a:i:1,i:3 a:i:1,i:3 a:i:7,i:7,i:7 a: a:i:3,i:2,i:1 a: b:1 b:0 a:s:a,s:b a:i:1,i:2
s:b ? i:2 a:s:a,s:b i:5 a:s:x,s:y a:s:a,s:b,s:c a:i:1,i:2,i:3 a:s:a,s:b,s:c
a:i:10,i:2,i:3 a:s:a b:1 b:0 b:1 a: a: b:1
""".split()

REFERENCE_EDGE = """
? ? ? ? i:1 i:31 a:i:1 i:31 a:i:1,i:2,i:3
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
    if (v.t == ARRAY) {
        std::string r = "a:";
        for (int i = 0; i < length(v); ++i) {
            if (i) r += ',';
            r += show(at(v, i));
        }
        return r;
    }
    if (v.t == DICT) {
        std::string r = "d:";
        for (int i = 0; i + 1 < length(v); i += 2) {
            if (i) r += ',';
            r += show(at(v, i)) + "=" + show(at(v, i + 1));
        }
        return r;
    }
    return "?";
}
static std::string line(V v) {
    std::string r;
    for (int i = 0; i < length(v); ++i) {
        if (i) r += ' ';
        r += show(at(v, i));
    }
    return r;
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
    printf("TRACE %s\n", line(props[FIELD_out]).c_str());
    printf("EDGE %s\n", line(props[FIELD_edge]).c_str());
    return 0;
}
"""

ORACLE = """extends SceneTree

func show(x) -> String:
\tif x is float:
\t\tvar b := PackedByteArray()
\t\tb.resize(4)
\t\tb.encode_float(0, x)
\t\treturn "f:%02x%02x%02x%02x" % [b[0], b[1], b[2], b[3]]
\tif x is int:
\t\treturn "i:%d" % x
\tif x is bool:
\t\treturn "b:%d" % int(x)
\tif x is Vector2:
\t\treturn "v:%s+%s" % [show(x.x).substr(2), show(x.y).substr(2)]
\tif x is String:
\t\treturn "s:" + x
\tif x is Array:
\t\tvar r := "a:"
\t\tfor i in x.size():
\t\t\tif i:
\t\t\t\tr += ","
\t\t\tr += show(x[i])
\t\treturn r
\tif x is Dictionary:
\t\tvar d := "d:"
\t\tvar first := true
\t\tfor k in x:
\t\t\tif not first:
\t\t\t\td += ","
\t\t\tfirst = false
\t\t\td += show(k) + "=" + show(x[k])
\t\treturn d
\treturn "?"

func dump(node, member) -> String:
\tvar parts := []
\tfor x in node.get(member):
\t\tparts.append(show(x))
\treturn " ".join(parts)

func _initialize() -> void:
\tvar scene = load("res://main.tscn").instantiate()
\troot.add_child(scene)
\tawait process_frame
\tprint("TRACE " + dump(scene, "out"))
\tprint("EDGE " + dump(scene, "edge"))
\tquit()
"""

# Bounds errors that Godot logs without stopping the script; the oracle drops
# these blocks (message plus the indented continuation lines) before asserting.
KNOWN_ERRORS = (
    "ERROR: Can't take value from empty array.",
    "ERROR: The calculated index",
)

MINIMAL = """extends Control

var out := []

func _ready() -> void:
\tout.append(abs(-2))
\tout.append(out.size())
\tout.append(out.is_empty())
"""


def write_project(folder, script=SCRIPT):
    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.godot").write_text(
        'config_version=5\n\n[application]\nconfig/name="AotLists"\nrun/main_scene="res://main.tscn"\n\n'
        "[display]\nwindow/size/viewport_width=1024\nwindow/size/viewport_height=600\n"
    )
    (folder / "main.tscn").write_text(
        '[gd_scene format=3]\n\n[ext_resource type="Texture2D" path="res://a.png" id="1"]\n'
        '[ext_resource type="Script" path="res://main.gd" id="2"]\n\n'
        '[node name="Main" type="Control"]\noffset_right = 1024.0\noffset_bottom = 600.0\nscript = ExtResource("2")\n\n'
        '[node name="Dot" type="TextureRect" parent="."]\noffset_right = 16.0\noffset_bottom = 16.0\ntexture = ExtResource("1")\n'
    )
    (folder / "main.gd").write_text(script)
    Image.new("RGBA", (8, 8), (255, 128, 0, 255)).save(folder / "a.png")


def export(project, out=None):
    env = dict(os.environ, GDNC=GDNC, C3D_AOT_SEED="59")
    if out:
        env["C3D_AOT_INSPECT"] = str(out)
    return subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", str(project), "--native-app", "--check"],
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600,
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
    if kind != other or kind not in ("f", "v", "i", "b", "s", "a", "d", "?"):
        return None
    if kind in ("f", "v"):
        parts_a, parts_b = a.split("+"), b.split("+")
        if len(parts_a) != len(parts_b):
            return None
        return max(ulp(x, y) for x, y in zip(parts_a, parts_b))
    return 0 if a == b else None


def filter_known_errors(text):
    """Drop the bounds-error blocks that Godot prints and the script survives."""
    lines, skipping = [], False
    for raw in text.splitlines():
        if skipping:
            if raw.startswith(("   ", "\t")):
                continue
            skipping = False
        if any(raw.startswith(known) for known in KNOWN_ERRORS):
            skipping = True
            continue
        lines.append(raw)
    return lines


def godot_trace(project):
    local = project.parent / "godot"
    shutil.copytree(project, local, ignore=shutil.ignore_patterns(".godot"))
    (local / "oracle.gd").write_text(ORACLE)
    oracle = [GODOT, "--headless", "--path", local]
    subprocess.run([*oracle, "--import"], check=True, timeout=120, capture_output=True)
    run = subprocess.run([*oracle, "--script", "res://oracle.gd"], check=True, text=True,
                         capture_output=True, timeout=60)
    lines = filter_known_errors(run.stdout + run.stderr)
    assert not any("ERROR" in s for s in lines), "\n".join(lines)
    shutil.rmtree(local)
    traces = {}
    for s in lines:
        if s.startswith("TRACE "):
            traces["trace"] = s[6:].split()
        elif s.startswith("EDGE "):
            traces["edge"] = s[5:].split()
    assert "trace" in traces and "edge" in traces, run.stdout + run.stderr
    return traces


@unittest.skipUnless(GDNC, "defina GDNC com o compilador Godot 4.8.stable.gdnc")
class AotListsTest(unittest.TestCase):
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
        host = cls.work / "inspect" / "lists_replay.cpp"
        host.write_text(
            '#include "app.cpp"\n#include "host.cpp"\n'
            + "".join(f"#define FIELD_{name} {symbols['fields'][name]}\n" for name in ("out", "edge"))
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

    def test_every_list_method_has_a_runtime_case(self):
        cases = set(re.findall(r"case (M_\w+)", (AOT / "lists.h").read_text()))
        self.assertEqual({f"M_{name}" for name in LIST_METHODS} - cases, set())
        self.assertIn("#define WITH_LISTS 1", self.app.splitlines())

    def test_values_match_godot(self):
        for member, reference in (("TRACE", REFERENCE_TRACE), ("EDGE", REFERENCE_EDGE)):
            (line,) = [s for s in self.trace.splitlines() if s.startswith(member + " ")]
            actual = line[len(member) + 1:].split()
            self.assertEqual(len(actual), len(reference), (len(actual), len(reference)))
            worst = 0
            for index, (got, want) in enumerate(zip(actual, reference)):
                gap = difference(got, want)
                self.assertIsNotNone(gap, f"{member}[{index}]: {got} != {want} (Godot)")
                self.assertLessEqual(gap, 8, f"{member}[{index}]: {got} está a {gap} ULPs de {want} (Godot)")
                worst = max(worst, gap)
        print(f"APP1 lists == Godot em {len(REFERENCE_TRACE) + len(REFERENCE_EDGE)} valores")


@unittest.skipUnless(GDNC and GODOT, "Godot e GDNC necessários")
class AotListsReferenceTest(unittest.TestCase):
    def test_recorded_reference_is_the_installed_godot(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            write_project(project)
            traces = godot_trace(project)
            self.assertEqual(traces["trace"], REFERENCE_TRACE)
            self.assertEqual(traces["edge"], REFERENCE_EDGE)


@unittest.skipUnless(GDNC, "defina GDNC com o compilador Godot 4.8.stable.gdnc")
class WiringTest(unittest.TestCase):
    def test_lists_header_stays_out_of_projects_that_do_not_use_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            write_project(project, MINIMAL)
            result = export(project, out=Path(tmp) / "inspect")
            self.assertEqual(result.returncode, 0, result.stdout[-2000:])
            app = (Path(tmp) / "inspect" / "app.cpp").read_text()
        self.assertIn("#define WITH_LISTS 0", app.splitlines())
        # The M_ enum always names every method; only a call site links lists.h.
        self.assertNotIn(",M_map,{", app)


if __name__ == "__main__":
    unittest.main()
