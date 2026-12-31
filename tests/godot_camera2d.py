"""Limites da Camera2D no perfil 2D ES5, com paridade medida no Godot 4.

O oráculo (fixtures/camera2d/oracle.gd) roda cada cena por N quadros e grava o
get_screen_center_position() da câmera. O app exportado roda no Node com a mesma
cena e os mesmos movimentos; o centro desenhado é inferido dos comandos de desenho
dos sprites e comparado quadro a quadro com o oráculo.

Regra medida no Godot 4.8 (sem zoom nem suavização): por eixo, o clamp recai sobre
o canto da tela dado pela posição global; região menor que a tela em DRAG_CENTER,
ou limites invertidos, centra a tela na região; em ANCHOR_MODE_FIXED o Godot compara
a própria posição com os limites, sem descontar o tamanho da tela; o offset da
câmera entra depois, sem sofrer limite.
"""

import argparse
import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build2d  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/camera2d"
DRIVER = ROOT / "tests/camera2d_driver.js"
GODOT = os.environ.get("GODOT", "godot")
STEPS = 10
SIZE = [320, 180]
COLS = ROWS = 8  # folha de sprites: o quadro da folha identifica o nó no comando de desenho
SCENES = ("main", "offset", "fixed", "equal", "small", "narrow", "inverted", "nolimit", "disabled", "smoothed")
BOX = dict(limit_left=100, limit_top=50, limit_right=700, limit_bottom=450)
# Campos de limite que o extrator deve exportar por cena (os demais ficam ausentes).
EXPORTED = {
    "main": BOX, "offset": BOX, "fixed": BOX,
    "disabled": dict(BOX, limit_enabled=False),
    "equal": dict(BOX, limit_right=420, limit_bottom=230),
    "small": dict(BOX, limit_right=300, limit_bottom=130),
    "narrow": dict(BOX, limit_right=300, limit_bottom=500),
    "inverted": dict(limit_left=300, limit_top=130, limit_right=100, limit_bottom=50),
    "nolimit": {},
    # limit_smoothed sem suavizacao de posicao: medido no Godot, nao muda o clamp.
    "smoothed": BOX,
}
LIMIT_KEYS = (*BOX, "limit_enabled")


@unittest.skipUnless(shutil.which(GODOT) and shutil.which("node"), "Godot ou Node ausente")
class Camera2DTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder = Path(cls.tmp.name)
        cls.project = cls.folder / "project"
        shutil.copytree(FIXTURE, cls.project, ignore=shutil.ignore_patterns(".godot"))
        # Folha 8 x 8 de quadros de 16 px, um tom por quadro.
        sheet = Image.new("RGB", (COLS * 16, ROWS * 16))
        for k in range(COLS * ROWS):
            sheet.paste((40 + 2 * k, 60, 200 - k), ((k % COLS) * 16, (k // COLS) * 16, (k % COLS) * 16 + 16, (k // COLS) * 16 + 16))
        sheet.save(cls.project / "sheet.png")
        proc = subprocess.run([GODOT, "--headless", "--path", cls.project, "--import"], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stdout[-2000:]

    def extract(self, scene):
        canvas = self.folder / f"{scene}.json"
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "-s", ROOT / "platforms/godot/scene2d.gd", "--",
                               f"res://{scene}.tscn", canvas], capture_output=True, text=True, timeout=180)
        self.assertNotIn("ERROR:", proc.stdout, proc.stdout[-2000:])
        self.assertTrue(canvas.is_file(), proc.stdout[-2000:])
        return json.loads(canvas.read_text())

    def oracle(self, scene):
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "-s", FIXTURE / "oracle.gd", "--",
                               f"res://{scene}.tscn", str(STEPS)], capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-2000:])
        lines = [line for line in proc.stdout.splitlines() if line.startswith("TRACE ")]
        self.assertEqual(len(lines), 1, proc.stdout[-2000:])
        return json.loads(lines[0][6:])

    def run_app(self, data, retained=False):
        captured = {}

        def preview(app, data, ms, dest):
            with tempfile.TemporaryDirectory() as tmp:
                for name in ("tree.js", "draw.js", "scenes.js"):
                    shutil.copy2(app / name, tmp)
                shutil.copy2(DRIVER, tmp)
                extra = ["retained"] if retained else []
                out = subprocess.run(["node", "--single-threaded", Path(tmp) / "camera2d_driver.js", tmp, str(STEPS), *extra],
                                     capture_output=True, text=True, timeout=60)
                self.assertEqual(out.returncode, 0, out.stderr[-2000:])
                captured.update(json.loads(out.stdout))

        args = argparse.Namespace(project=self.project, scene="res://main.tscn", native_app=False, gdnc=None, godot=GODOT,
                                  ms=200, store_zip=False, s31_zip=None, check=False, preview=True, deploy=None)
        # O Node 24 deste host derruba o lint por sinal (defeito do V8, não do app).
        # Erro de sintaxe ES5 continua falhando o teste.
        real_node = build2d.node

        def lint_only_once(cmd, timeout=30, **kwargs):
            try:
                return real_node(cmd, timeout=timeout, **kwargs)
            except subprocess.CalledProcessError as exc:
                if exc.returncode > 0:
                    raise
                print("C3D: lint ignorado: o Node encerrou por sinal.")

        # O build consome campos de data (scripts): cada rodada parte de uma cópia.
        with mock.patch.object(build2d, "preview", preview), mock.patch.object(build2d, "node", lint_only_once), \
                contextlib.redirect_stdout(io.StringIO()):
            build2d.build(copy.deepcopy(data), args)
        return captured

    @staticmethod
    def camera_item(node):
        if node.get("type") == "Camera2D":
            return node
        for child in node.get("children", []):
            hit = Camera2DTest.camera_item(child)
            if hit:
                return hit
        return None

    @staticmethod
    def drawn_offsets(out, frame):
        """Offsets de desenho (tela - mundo) dados pelos sprites desenhados inteiros no quadro."""
        z = out["scale"]
        ox = (1024 - z * out["size"][0]) // 2
        oy = (600 - z * out["size"][1]) // 2
        sources = {}
        for _, x, y, image in out["sprites"]:
            atlas = out["images"][image]
            sources[(round(atlas[0] * z), round(atlas[1] * z), round(atlas[2] * z), round(atlas[3] * z))] = (x, y, atlas[2], atlas[3])
        offsets = []
        for cmd in frame:
            if cmd[0] != "image":
                continue
            _, sx, sy, w, h, px, py = cmd
            hit = sources.get((sx, sy, w, h))
            if hit is None:
                continue  # cortado pela borda da tela
            x, y, fw, fh = hit
            # px = round(ox + round(sx * z) - largura * z / 2): sx é a posição lógica do centro do sprite na tela.
            offsets.append(((px - ox + fw * z / 2) / z - x, (py - oy + fh * z / 2) / z - y))
        return offsets

    def check_frames(self, scene, data, oracle, retained=False):
        out = self.run_app(data, retained)
        self.assertEqual(out["size"], SIZE)
        self.assertEqual(out["repaint"], retained, scene)
        frames, trace = out["frames"], oracle["trace"]
        self.assertEqual(len(trace), STEPS + 1)
        self.assertEqual(len(frames), STEPS)
        for k, frame in enumerate(frames, start=1):
            forced, position = trace[k][:2], trace[k][2:4]
            offsets = self.drawn_offsets(out, frame)
            self.assertTrue(offsets, f"{scene} quadro {k}: nenhum sprite inteiro na tela")
            for dx, dy in offsets:
                self.assertAlmostEqual(dx, offsets[0][0], delta=1e-9, msg=f"{scene} quadro {k}: sprites discordam em x")
                self.assertAlmostEqual(dy, offsets[0][1], delta=1e-9, msg=f"{scene} quadro {k}: sprites discordam em y")
            # get_screen_center_position() = metade da tela - offset de desenho, nos dois modos de âncora.
            center = [SIZE[0] / 2 - offsets[0][0], SIZE[1] / 2 - offsets[0][1]]
            # Posição fracionária: o desenho arredonda a meio pixel físico.
            delta = 1e-9 if position[0] == int(position[0]) and position[1] == int(position[1]) else 0.5 / out["scale"]
            self.assertAlmostEqual(center[0], forced[0], delta=delta, msg=f"{scene} quadro {k}: centro x")
            self.assertAlmostEqual(center[1], forced[1], delta=delta, msg=f"{scene} quadro {k}: centro y")
        # Os getters devolvem os limites vigentes, iguais aos do oráculo depois das mudanças.
        self.assertEqual(out["cam"]["limits"], oracle["limits"], scene)
        self.assertEqual(out["cam"]["position"], [float(v) for v in trace[STEPS][2:4]], scene)
        return out

    def test_limits_match_godot(self):
        for scene in SCENES:
            with self.subTest(scene=scene):
                data = self.extract(scene)
                self.assertEqual(data.get("errors", []), [])
                item = self.camera_item(data["scenes"][f"res://{scene}.tscn"])
                self.assertEqual({key: item[key] for key in LIMIT_KEYS if key in item}, EXPORTED[scene])
                self.assertEqual(item["center"], scene != "fixed")
                oracle = self.oracle(scene)
                # Em retained o desenho é retido: só se repete quando uma propriedade vigiada muda.
                for retained in (False, True):
                    out = self.check_frames(scene, data, oracle, retained)
                    before = out["cam"]["before"]
                    self.assertEqual({key: before[key] for key in LIMIT_KEYS if before.get(key) is not None}, EXPORTED[scene])

    def test_automatic_drag_is_an_error(self):
        """O perfil nao implementa o arrasto automatico: melhor erro claro que silencio."""
        data = self.extract("drag")
        self.assertTrue(any("arrasto automático" in error for error in data.get("errors", [])), data.get("errors"))

    def test_godot_updates_camera_after_parent_process(self):
        """A câmera é filha do nó que a move (como um Player): o Godot atualiza o
        scroll depois do _process do pai, e o desenho do quadro já usa a posição
        nova, como o runtime. Uma câmera em ramo anterior ao script ficaria um
        quadro atrasada; o runtime não reproduz esse caso."""
        trace = self.oracle("main")["trace"]
        for k in range(1, STEPS + 1):
            self.assertEqual(trace[k][4:6], trace[k][:2], f"quadro {k}")
        self.assertNotEqual(trace[2][:2], trace[1][:2])


if __name__ == "__main__":
    unittest.main()
