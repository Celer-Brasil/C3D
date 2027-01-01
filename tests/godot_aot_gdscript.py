"""APP1 2D: GDScript de jogo real pelo caminho completo (GDNC → C++ → host) contra o Godot 4.8.

O fixture tests/fixtures/gdscript_app1 reúne o que um jogo usa no dia a dia: String,
Array e Dictionary, enum e constantes Array/Dictionary, match, is/as, singletons,
Object.set/get/has_method/call_deferred/find_child, Callable.call, range/randomize,
JSON, Engine, Window.size, laços, sinais e deferreds. O mesmo script roda no Godot
(oráculo) e no C++ gerado; cada item sai por str() e as duas listas têm de coincidir
(número com tolerância de float). Outro teste confere que a exportação recusa tudo
de uma vez, cada recusa com o arquivo e a linha.

    GDNC=... .venv/bin/python -m unittest tests.godot_aot_gdscript
"""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AOT = ROOT / "platforms/godot/aot"
SDK = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
GDNC = os.environ.get("GDNC") or shutil.which("gdnc")
GODOT = os.environ.get("GODOT") or shutil.which("godot")
FIXTURE = ROOT / "tests/fixtures/gdscript_app1"

ORACLE = """extends SceneTree

func _initialize() -> void:
	call_deferred("run")

func run() -> void:
	var game = load("res://main.tscn").instantiate()
	root.add_child(game)
	await process_frame
	await process_frame
	for i in range(game.out.size()):
		print("P%d %s" % [i, game.out[i]])
	quit()
"""

DRIVER = r"""
#include <string>
using namespace app;

// Como o "%s" do oráculo: qualquer valor vira texto no formato do Godot.
static std::string text(V v) { V s = cast(v, STR); return str(s); }

int main() {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    stepHost(16);
    stepHost(16);
    if (error) { printf("ERROR %d\n", error); return 1; }
    V out = nodes[root].v[FIELD_out];
    for (int i = 0; i < length(out); ++i)
        printf("P%d %s\n", i, text(at(out, i)).c_str());
    return 0;
}
"""

# O que o APP1 2D recusa hoje, uma linha de cada vez, para conferir o relatório completo.
# Só entra o que o analisador do Godot aceita: nome inexistente ele mesmo recusa antes do C3D.
REFUSALS = """extends Control

func _ready() -> void:
	var a := Vector3(1, 2, 3)
	var b: Vector3 = Vector3(0, 0, 1)
	print(a.cross(b))
	print(str_to_var("1"))
	print(Rect2(0, 0, 1, 1).grow(1))
	var w := get_window().mode
	print(Engine.max_fps)
"""


def copy_fixture(parent):
    folder = parent / "project"
    shutil.copytree(FIXTURE, folder, ignore=shutil.ignore_patterns(".godot", "*.uid"))
    return folder


def godot_lines(project):
    local = project.parent / "godot"
    shutil.copytree(project, local, ignore=shutil.ignore_patterns(".godot"))
    (local / "oracle.gd").write_text(ORACLE)
    cmd = [GODOT, "--headless", "--path", str(local)]
    subprocess.run([*cmd, "--import"], check=True, capture_output=True, timeout=120)
    run = subprocess.run([*cmd, "--script", "res://oracle.gd"], text=True, capture_output=True, timeout=60)
    shutil.rmtree(local)
    # O fixture analisa JSON inválido e formata com % errado de propósito; o Godot
    # avisa (essas duas famílias) e segue com nulo ou com o formato original.
    tolerated = ("Parse JSON failed", "String formatting error")
    errors = [
        line for line in (run.stdout + run.stderr).splitlines()
        if "ERROR:" in line and not any(kind in line for kind in tolerated)
    ]
    assert not errors, errors
    return [line for line in run.stdout.splitlines() if line.startswith("P")]


def export(project, out=None):
    env = dict(os.environ, GDNC=GDNC)
    if out:
        env["C3D_AOT_INSPECT"] = str(out)
    return subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", str(project), "--native-app", "--check"],
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
    )


def app1_lines(work):
    inspect = work / "inspect"
    result = export(work / "project", out=inspect)
    assert result.returncode == 0 and "C3D 2D OK" in result.stdout, result.stdout[-4000:]
    symbols = json.loads((inspect / "symbols.json").read_text())
    host = inspect / "replay.cpp"
    host.write_text('#include "app.cpp"\n#include "host.cpp"\n#define FIELD_out %d\n' % symbols["fields"]["out"] + DRIVER)
    binary = work / "replay"
    built = subprocess.run(
        ["g++", "-std=c++17", "-g", "-O1", "-fwrapv", "-no-pie", "-fsanitize=address,undefined",
         "-fno-sanitize-recover=all", "-DC3D_TEST", "-I", str(inspect), "-I", str(AOT),
         "-I", str(SDK / "tools/native/common"), str(host), "-o", str(binary)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
    )
    assert built.returncode == 0, built.stdout[-4000:]
    run = subprocess.run([binary], cwd=work, text=True, capture_output=True, timeout=60)
    assert run.returncode == 0 and "ERROR" not in run.stdout, run.stdout + run.stderr[-2000:]
    return [line for line in run.stdout.splitlines() if line.startswith("P")]


def number(text):
    try:
        return float(text)
    except ValueError:
        return None


def same(expected, actual):
    if expected == actual:
        return True
    a, b = number(expected), number(actual)
    return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-6)


# OS.has_feature depende da plataforma onde roda: o oráculo é o PC, o APP1 é a S31.
PLATFORM = {'has_feature("pc")': "false", 'has_feature("celeros")': "true"}


@unittest.skipUnless(GDNC and GODOT, "defina GDNC com o Godot 4.8.stable.gdnc e GODOT com o editor")
class GdscriptParityTest(unittest.TestCase):
    """O fixture roda no Godot e no C++ gerado; cada linha tem de coincidir."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.project = copy_fixture(cls.work)
        (cls.project / "project.godot").write_text(
            (cls.project / "project.godot").read_text().replace('config/name="Probe"', 'config/name="GdscriptApp1"')
        )
        cls.expected = godot_lines(cls.project)
        cls.actual = app1_lines(cls.work)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_oracle_ran(self):
        # 150 linhas de str(): o oráculo tem de ter rodado o script inteiro.
        self.assertGreater(len(self.expected), 120)
        self.assertEqual(len(self.expected), len(self.actual))

    def test_every_line_matches_godot(self):
        self.assertEqual(len(self.expected), len(self.actual))
        source = (self.project / "main.gd").read_text().splitlines()
        expressions = [line.strip() for line in source if "out.append(" in line]
        self.assertEqual(len(expressions), len(self.expected), "um out.append por linha")
        wrong = []
        for i, (g, a) in enumerate(zip(self.expected, self.actual)):
            expected = next((v for k, v in PLATFORM.items() if k in expressions[i]), g.split(" ", 1)[1])
            if not same(expected, a.split(" ", 1)[1]):
                wrong.append((g, a, expressions[i]))
        self.assertEqual(wrong[:12], [], f"{len(wrong)} linhas diferentes")


class GdscriptRefusalsTest(unittest.TestCase):
    """A exportação lista todas as recusas de uma vez, cada uma com arquivo e linha."""

    @classmethod
    def setUpClass(cls):
        if not GDNC:
            raise unittest.SkipTest("defina GDNC com o compilador Godot 4.8.stable.gdnc")
        cls.tmp = tempfile.TemporaryDirectory()
        project = copy_fixture(Path(cls.tmp.name))
        (project / "main.gd").write_text(REFUSALS)
        cls.result = export(project)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_refusal_is_reported_together(self):
        self.assertNotEqual(self.result.returncode, 0)
        report = "\n".join(line for line in self.result.stdout.splitlines() if "main.gd:L" in line)
        lines = {int(m) for m in re.findall(r"main\.gd:L(\d+)", report)}
        self.assertEqual(lines, {4, 5, 6, 7, 8, 9, 10}, report)
        for message in ("Vector3 requer o perfil APP1 3D", "chamada str_to_var", "chamada grow",
                        "Window.mode não está disponível", "Engine.max_fps não está disponível"):
            self.assertIn(message, report)


if __name__ == "__main__":
    unittest.main()
