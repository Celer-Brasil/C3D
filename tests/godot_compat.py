"""Paridade do perfil 3D com o projeto Godot e o pipeline de compatibilidade.

Sem placa: a cena sai do addon pelo Godot headless, o pacote passa pelo build.py
e o previa do PC usa o mesmo nucleo C++ da S31. O projeto de teste tem viewport
4:3, uma clear color propria, acoes no gamepad e um no que a S31 ignora.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build, export_options  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/compat"
ADDON = ROOT / "examples/godot/addons/c3d"
GODOT = os.environ.get("GODOT", "godot")
CLEAR = (51, 102, 153)  # Color(0.2, 0.4, 0.6) no project.godot do fixture


def toolchain_ready():
    return build.sdk_path() is not None and build.toolchain()


class PolicyTest(unittest.TestCase):
    def test_adaptive_defaults_and_validation(self):
        self.assertEqual(build.adaptive_scale({}), (6, 18.0, 15.5))
        self.assertEqual(build.adaptive_scale({"adaptive": False}), (0, 0.0, 0.0))
        self.assertEqual(build.adaptive_scale({"adaptive": {"max_scale": 4}}), (4, 18.0, 15.5))
        for bad in [{"adaptive": True}, {"adaptive": {"max_scale": 3}}, {"adaptive": {"scale": 4}},
                    {"adaptive": {"budget_ms": 10, "recover_ms": 10}}, {"adaptive": {"budget_ms": 0}}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build.adaptive_scale({"adaptive": bad})

    def test_camera_follows_project_viewport(self):
        # Godot abre o campo vertical e mostra na horizontal a proporcao da viewport.
        base = dict(path="Camera", eye=[0, -5, 2], forward=[0, 1, 0], fov=75, valid=True)
        wide = build.camera_options([dict(base, vertical=True, viewport=[1024, 600])], [dict(at=[0, 0, 0])])
        four = build.camera_options([dict(base, vertical=True, viewport=[800, 600])], [dict(at=[0, 0, 0])])
        horizontal = build.camera_options([dict(base, vertical=False)], [dict(at=[0, 0, 0])])
        expected = 0.5 / math.tan(math.radians(37.5))
        self.assertAlmostEqual(wide["focal"], expected * 600 / 1024, places=6)
        self.assertAlmostEqual(four["focal"], expected * 600 / 800, places=6)
        self.assertAlmostEqual(horizontal["focal"], expected, places=6)
        # Sem a viewport gravada (pacote antigo), o formato do painel da S31.
        legacy = dict(base, vertical=True)  # pacote antigo: sem a viewport gravada
        self.assertAlmostEqual(build.camera_options([legacy], [dict(at=[0, 0, 0])])["focal"], expected * 600 / 1024, places=6)

    def test_export_options_accept_adaptive(self):
        for data, error in [
            ({"version": 1, "adaptive": False}, None),
            ({"version": 1, "adaptive": {"max_scale": 8, "budget_ms": 20, "recover_ms": 16}}, None),
            ({"version": 1, "adaptive": True}, "adaptive deve ser false"),
            ({"version": 1, "adaptive": {"max_scale": 5}}, "adaptive.max_scale"),
            ({"version": 1, "adaptive": {"recover_ms": 20, "budget_ms": 20}}, "recover_ms"),
            ({"version": 1, "adaptive": {"budget_ms": "18"}}, "adaptive.budget_ms"),
        ]:
            with self.subTest(data=data):
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        export_options.load(FIXTURE, json.dumps(data))
                else:
                    self.assertEqual(export_options.load(FIXTURE, json.dumps(data)), data)

    def test_limit_errors_name_the_largest_meshes(self):
        mesh = lambda faces: type("Mesh", (), {"faces": [()] * faces})()  # noqa: E731
        models = {"l0m0": mesh(900), "l0m1": mesh(50)}
        labels = {"l0m0": "Farol/Torre", "l0m1": "Farol/Lampada"}
        self.assertEqual(build.offenders(models, labels), "Farol/Torre (900 tris), Farol/Lampada (50 tris).")
        # 5200 faces de nove vertices: passa dos 5000 do perfil e a mensagem diz onde cortar.
        piece = dict(path="Ilha/Rocha", at=[0, 1, 0], surfaces=[dict(
            points=[[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)],
            indices=[i % 8 for i in range(3 * 5200)], double=False, glow=True, color=0x808080)])
        camera = dict(valid=True, path="Camera", current=True, eye=[-5, 0, 0], forward=[1, 0, 0], fov=90, vertical=True)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, r"5200 triangulos simultaneos.*Ilha/Rocha \(5200 tris\)"):
            build.package(dict(name="Ilha", objects=[piece], scenery=[], controllers=[], regions=[], lights=[], cameras=[camera]), Path(tmp))


@unittest.skipUnless(shutil.which(GODOT), "Godot ausente")
class CompatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "project"
        shutil.copytree(FIXTURE, self.project, ignore=shutil.ignore_patterns(".godot"))
        shutil.copytree(ADDON, self.project / "addons/c3d")

    def godot(self, *args, env=None, check=True):
        return subprocess.run([GODOT, "--headless", "--path", self.project, *args], check=check, text=True,
                              capture_output=True, timeout=180, env=dict(os.environ, **(env or {})))

    def extract(self):
        self.godot("--import")
        proc = self.godot("-s", ROOT / "tests/compat_extract.gd", env={"C3D_SCENE": "res://world.tscn"})
        self.assertNotIn("ERROR:", proc.stdout + proc.stderr)
        (line,) = [s for s in proc.stdout.splitlines() if s.startswith("EXTRACT ")]
        return json.loads(line[len("EXTRACT "):])

    def run_export(self, *args):
        env = dict(os.environ, C3D_ROOT=str(ROOT))
        proc = subprocess.run([sys.executable, ROOT / "platforms/godot/export.py", self.project, *args],
                              text=True, capture_output=True, timeout=600, env=env)
        return proc

    def test_scene_json_matches_the_project(self):
        data = self.extract()
        self.assertEqual(data["errors"], [])
        # Sem WorldEnvironment, o fundo e a clear color do projeto, como no PC.
        expected = CLEAR[0] << 16 | CLEAR[1] << 8 | CLEAR[2]
        self.assertEqual((data["environment"]["background"], data["clear"]), (expected, expected))
        self.assertEqual(data["viewport"], [800, 600])
        camera = build.camera_options(data["cameras"], data["objects"] + data["scenery"])
        self.assertAlmostEqual(camera["focal"], 0.5 / math.tan(math.radians(37.5)) * 600 / 800, places=6)
        # Teclado e gamepad do InputMap chegam pelo barramento; A do gamepad age sozinho.
        # Acoes do projeto e as ui_* padrao (setas e direcional) valem na S31 tambem.
        self.assertEqual((data["actions"]["move_left"], data["actions"]["act"], data["actions"]["ui_left"]), ("left", "accept", "left"))
        self.assertEqual(sorted(data["bus"]["left"]), [4, 80])
        self.assertEqual(sorted(data["bus"]["accept"]), [8, 40, 44])
        self.assertTrue(data["bus"]["pad"])
        # O que a S31 ignora aparece como perda, com o caminho do no.
        self.assertTrue(any("ignorando Label3D" in w and w.startswith("CompatLab/Sign") for w in data["warnings"]), data["warnings"])

    @unittest.skipUnless(toolchain_ready(), "SDK CelerOS ou toolchain RISC-V ausente")
    def test_package_carries_bus_adaptive_and_permission(self):
        target = Path(self.tmp.name) / "game.zip"
        proc = self.run_export("--zip", target)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with zipfile.ZipFile(target) as bundle:
            manifest = json.loads(bundle.read("CompatLab/app.json"))
            catalog = json.loads(bundle.read("CompatLab/models.js").decode()[len("module.exports="):-2])
            main = bundle.read("CompatLab/main.js").decode()
        self.assertIn("input", manifest["permissions"])
        self.assertEqual(catalog["levels"][0]["bus"]["pad"], True)
        self.assertEqual(sorted(catalog["levels"][0]["bus"]["left"]), [4, 80])
        self.assertEqual(catalog["adaptive"], {"max_scale": 6, "budget_ms": 18.0, "recover_ms": 15.5})
        # O runtime le o barramento e so pede o adaptive quando o pacote traz os limites.
        self.assertIn("Input.poll()", main)
        self.assertIn("g.adaptiveScale(", main)
        self.assertLess(main.index("if (!g.frame(dt))"), main.index("S.playWav("))

    @unittest.skipUnless(toolchain_ready(), "SDK CelerOS ou toolchain RISC-V ausente")
    def test_adaptive_off_in_options(self):
        (self.project / "c3d.export.json").write_text(json.dumps(dict(version=1, adaptive=False)))
        target = Path(self.tmp.name) / "game.zip"
        proc = self.run_export("--zip", target)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with zipfile.ZipFile(target) as bundle:
            catalog = json.loads(bundle.read("CompatLab/models.js").decode()[len("module.exports="):-2])
        self.assertIs(catalog["adaptive"], False)
        self.assertNotIn("Resolução adaptativa", proc.stdout)

    @unittest.skipUnless(toolchain_ready(), "SDK CelerOS ou toolchain RISC-V ausente")
    def test_check_report_lists_runtime_losses_and_optimizations(self):
        report = Path(self.tmp.name) / "report.json"
        proc = self.run_export("--check", "--report", report)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(report.read_text())
        self.assertTrue(data["check"])
        self.assertIn("3D C3D", data["runtime"])
        self.assertEqual(data["errors"], [])
        self.assertTrue(any("ignorando Label3D" in w for w in data["warnings"]), data["warnings"])
        self.assertTrue(any("Resolução adaptativa" in a for a in data["auto"]), data["auto"])
        self.assertTrue(any("XespV" in a for a in data["auto"]))
        self.assertIsInstance(data["image_bytes"], int)
        self.assertGreater(data["image_bytes"], 0)
        self.assertEqual(data["stats"]["triangles"], 12)
        self.assertIn("C3D: módulo S31 compilado", proc.stdout)
        self.assertIn("C3D AVISOS: 1 perdas", proc.stdout)

    def test_preview_paints_the_project_clear_color(self):
        proc = self.run_export("--preview")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with Image.open(ROOT / "build/godot/CompatLab.png") as frame:
            top_left = frame.convert("RGB").getpixel((4, 4))
        # RGB565 e o dither do ceu mudam cada canal em ate 8; o ceu padrao antigo
        # (0x3477b4) difere mais que isso em verde e azul.
        self.assertTrue(all(abs(a - b) <= 8 for a, b in zip(top_left, CLEAR)), top_left)
        self.assertGreater(abs(top_left[1] - 119) + abs(top_left[2] - 180), 24, top_left)


if __name__ == "__main__":
    unittest.main()
