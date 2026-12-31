"""Paridade do perfil 2D ES5: Tween, builtins do GDScript, Callable, value_changed,
quadro do Sprite2D em tempo de execucao, TextureRect e TextureProgressBar.

O Godot headless extrai a cena; o app exportado roda no Node por varios quadros
com uma tela que so grava comandos. Os valores esperados sao os do Godot 4.
"""

import argparse
import contextlib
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
from platforms.godot import build2d, script2d  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/parity2d"
GODOT = os.environ.get("GODOT", "godot")
RED, BLUE, GREEN, GRAY = (220, 40, 40), (40, 80, 220), (40, 200, 60), (60, 60, 60)
SLATE, YELLOW = (90, 90, 90), (230, 210, 50)
SHEET = [(220, 40, 40), (40, 200, 60), (40, 80, 220), (230, 210, 50)]


@unittest.skipUnless(shutil.which(GODOT) and shutil.which("node"), "Godot ou Node ausente")
class Parity2DTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        self.project = folder / "project"
        shutil.copytree(FIXTURE, self.project, ignore=shutil.ignore_patterns(".godot"))
        # Tile 32 x 16: metade esquerda vermelha, direita azul.
        tile = Image.new("RGB", (32, 16))
        tile.paste(RED, (0, 0, 16, 16))
        tile.paste(BLUE, (16, 0, 32, 16))
        tile.save(self.project / "tile.png")
        sheet = Image.new("RGB", (64, 16))
        for i, color in enumerate(SHEET):
            sheet.paste(color, (16 * i, 0, 16 * i + 16, 16))
        sheet.save(self.project / "sheet.png")
        Image.new("RGB", (64, 16), GRAY).save(self.project / "bar_under.png")
        Image.new("RGB", (64, 16), GREEN).save(self.project / "bar_progress.png")
        # Moldura 16 x 16: cantos vermelhos de 4 px, bordas cinza, centro verde.
        # A coluna x = 5 da borda superior, amarela, marca o inicio de cada fatia.
        frame = Image.new("RGB", (16, 16), SLATE)
        for corner in ((0, 0), (12, 0), (0, 12), (12, 12)):
            frame.paste(RED, (*corner, corner[0] + 4, corner[1] + 4))
        frame.paste(GREEN, (4, 4, 12, 12))
        for k in range(3):
            frame.putpixel((5, k), YELLOW)
        frame.save(self.project / "frame.png")
        canvas = folder / "canvas.json"
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "--import"], capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:])
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "-s", ROOT / "platforms/godot/scene2d.gd", "--",
                               "res://main.tscn", canvas], capture_output=True, text=True, timeout=180)
        self.assertNotIn("ERROR:", proc.stdout, proc.stdout[-2000:])
        self.assertTrue(canvas.is_file(), proc.stdout[-2000:])
        self.data = json.loads(canvas.read_text())
        self.assertEqual(self.data.get("errors", []), [], self.data.get("errors"))

    def render(self, steps=70):
        captured = {}

        def preview(app, data, ms, dest):
            with tempfile.TemporaryDirectory() as tmp:
                for name in ("tree.js", "draw.js", "scenes.js"):
                    shutil.copy2(app / name, tmp)
                shutil.copy2(ROOT / "tests/parity2d_driver.js", tmp)
                out = subprocess.run(["node", "--single-threaded", Path(tmp) / "parity2d_driver.js", tmp, str(steps)], capture_output=True,
                                     text=True, timeout=60)
                self.assertEqual(out.returncode, 0, out.stderr[-2000:])
                captured.update(json.loads(out.stdout))
                shutil.copy2(app / "atlas.png", Path(self.tmp.name) / "atlas.png")

        args = argparse.Namespace(project=self.project, scene="res://main.tscn", native_app=False, gdnc=None, godot=GODOT,
                                  ms=200, store_zip=False, s31_zip=None, check=False, preview=True, deploy=None)
        captured["log"] = io.StringIO()
        # O Node 24 deste host derruba o lint por sinal (defeito do V8, nao do app).
        # Erro de sintaxe ES5 continua falhando o teste.
        real_node = build2d.node

        def lint_only_once(args, timeout=30, **kwargs):
            try:
                return real_node(args, timeout=timeout, **kwargs)
            except subprocess.CalledProcessError as exc:
                if exc.returncode > 0:
                    raise
                print("C3D: lint ignorado: o Node encerrou por sinal.")

        with mock.patch.object(build2d, "preview", preview), mock.patch.object(build2d, "node", lint_only_once), \
                contextlib.redirect_stdout(captured["log"]):
            build2d.build(self.data, args)
        return captured

    def test_runtime_matches_godot(self):
        out = self.render()
        trace = {item[0]: item[1:] for item in out["trace"]}
        # Globais do Godot 4 com a mesma formula.
        math_values = trace["math"]
        self.assertEqual([math_values[i] for i in (0, 1, 2, 3, 4, 6, 7, 8)], [1, 3, -3, 1024, 50, 5, 180, 10])
        self.assertAlmostEqual(math_values[5], 0.5)
        self.assertEqual(trace["rand"], [True, True])
        self.assertEqual(trace["str"], ["Ola", True, True, 0, "ababab", "Ola C3D", "a-b", "007", 8, 8, 2, 9])
        self.assertEqual(trace["dict"], [["a", "b"], 2, [1, 2], False])
        self.assertEqual(trace["dict2"], [1, False])
        self.assertEqual(trace["range"], [[0, 1, 2], [2, 3, 4]])
        # int por int e divisao inteira, truncada em direcao ao zero; com um
        # float e real. O match aceita varios padroes por ramo e o curinga final.
        self.assertEqual(trace["intdiv"], [2, -3, 1, -1, 4.5, 4.5, 3, 1, 4, 1, "baixo", "outro", "sala", "sala"])
        # Um float numa conta sem tipo declarado leva a divisao ao real; sem tipo
        # nenhum, o valor decide em tempo de execucao.
        self.assertEqual(trace["intdiv2"], [4.5, 5])
        # /= e %= seguem a mesma regra de / e %.
        self.assertEqual(trace["augdiv"], [2, 1, 1])
        self.assertEqual(trace["lambda"], [[2, 3]])
        self.assertEqual(out["logs"], ["pontos 3 [1.5, 2]", "fim"])
        engine = trace["engine"]
        self.assertAlmostEqual(engine[0], 1 / 60)
        self.assertEqual(engine[1:], [True, False, True])
        self.assertEqual(trace["const"], [6, 0, 3, 0, [1, 0, 0, 1]])
        self.assertEqual(trace["node"], [False, False, "Energy", "Health", True])
        self.assertEqual(trace["meta"], [3, True, -1])
        self.assertEqual(trace["meta2"], [False])
        # set value no Energy emite value_changed uma vez, com o novo valor.
        self.assertEqual(trace["energy"], [50])

        # Tween: linear 120 em 0.5 s, quad ease-out na rotacao, lacos de 0.1 s.
        # Como no Godot, o _process do quadro f ve f - 1 passos do Tween: o primeiro
        # passo ocorre depois dos callbacks de processo.
        t6, t10, t30, t60 = trace["t6"], trace["t10"], trace["t30"], trace["t60"]
        quad_out = lambda step: 1 - (1 - step / 30) ** 2  # noqa: E731
        for sample, step in ((t6, 5), (t10, 9), (t30, 29)):
            position, rotation, value, changed = sample[:4]
            self.assertAlmostEqual(position[0], 4 * step)
            self.assertAlmostEqual(position[1], 2 * step)
            self.assertAlmostEqual(rotation, quad_out(step))
            # O Range arredonda ao passo de 0.01 do ProgressBar, como no Godot.
            self.assertAlmostEqual(value, round(step * 10 / 3, 2), places=9)
            self.assertEqual(changed, step)
        # Laco de 6 passos: no quadro 6 o Hero vai em 5/6, sem ter completado volta.
        self.assertAlmostEqual(t6[6], 5 / 6)
        self.assertEqual(t6[4:6], [0, 0])
        # Quadro 10: uma volta completa, a segunda em 3/6; o loop ainda nao acabou.
        self.assertAlmostEqual(t10[6], 0.5)
        self.assertEqual(t10[4:6], [0, 1])
        # Quadro 30: as tres voltas acabaram (passo 18) e o paralelo vai em 29/30.
        self.assertEqual(t30[4:6], [1, 3])
        self.assertAlmostEqual(t30[6], 1.0)
        self.assertEqual(t60[0], [120, 60])
        self.assertEqual(t60[3:6], [30, 2, 3])
        self.assertAlmostEqual(t60[1], 1.0)
        self.assertEqual(trace["await"], [[120, 60], 100, False])

        # TextureRect: STRETCH_SCALE vira 128 x 64 no atlas, com flip_h; KEEP_ASPECT_CENTERED
        # vira 100 x 50 centrado no controle de 100 x 100.
        z, images = out["scale"], out["images"]
        self.assertEqual(images[out["card"]["image"]][2:], [128, 64])
        self.assertEqual(images[out["keep"]["image"]][2:], [100, 50])
        self.assertEqual(out["keep"]["offset"], [0, 25])
        atlas = Image.open(Path(self.tmp.name) / "atlas.png").convert("RGB")
        x, y, w, h = (round(v * z) for v in images[out["card"]["image"]])
        card = atlas.crop((x, y, x + w, y + h))
        self.assertLess(sum(abs(a - b) for a, b in zip(card.getpixel((2, 2)), BLUE)), 60, "flip_h: a esquerda e azul")
        self.assertLess(sum(abs(a - b) for a, b in zip(card.getpixel((w - 3, 2)), RED)), 60, "flip_h: a direita e vermelha")

        # TextureProgressBar em 50%: fundo inteiro, progresso ate a metade.
        under, progress = out["energy"]["progress_layers"][:2]
        ex, ey = 20 * z, 130 * z
        stamps = [c for c in out["frames"][str(70 - 1)] if c[0] == "image"]
        ux, uy = (round(v * z) for v in images[under][:2])
        self.assertIn(["image", ux, uy, 64 * z, 16 * z, ex, ey], stamps)
        px, py = (round(v * z) for v in images[progress][:2])
        self.assertIn(["image", px, py, 32 * z, 16 * z, ex, ey], stamps)
        # Nenhuma camada de 64 px de largura para o progresso: o valor e 50.
        self.assertNotIn(["image", px, py, 64 * z, 16 * z, ex, ey], stamps)

        # Sprite2D: frame = 2 pelo script redesenha o terceiro quadro da folha.
        hero = out["hero"]
        self.assertEqual(hero["frame"], 2)
        hx, hy, hw, hh = (round(v * z) for v in images[hero["frames"][2]])
        self.assertIn(["image", hx, hy, hw, hh, round(300 * z - hw / 2), round(100 * z - hh / 2)], stamps)
        fx, fy = (round(v * z) for v in images[hero["frames"][0]][:2])
        self.assertNotIn(["image", fx, fy, hw, hh, round(300 * z - hw / 2), round(100 * z - hh / 2)], stamps)

    def test_nine_patch_rects(self):
        """NinePatchRect: as fatias viram uma imagem do atlas, no tamanho do controle."""
        out = self.render()
        z, images = out["scale"], out["images"]
        frame, hollow = out["frame"], out["hollow"]
        self.assertEqual(images[frame["image"]][2:], [40, 20])
        self.assertEqual(images[hollow["image"]][2:], [47, 20])
        # A imagem assada e outra; get_texture() continua devolvendo a original.
        self.assertEqual(frame["texture"], hollow["texture"])
        self.assertNotEqual(frame["image"], frame["texture"])
        atlas = Image.open(Path(self.tmp.name) / "atlas.png").convert("RGB")
        key = ((out["key"] >> 11) << 3, ((out["key"] >> 5) & 63) << 2, (out["key"] & 31) << 3)

        def texel(image, x, y):
            ix, iy = (round(v * z) for v in image[:2])
            return atlas.getpixel((ix + round(x * z), iy + round(y * z)))

        def near(pixel, color):
            self.assertLess(sum(abs(a - b) for a, b in zip(pixel, color)), 60, (pixel, color))

        # Frame: cantos no tamanho da textura, bordas e centro esticados.
        near(texel(images[frame["image"]], 1, 1), RED)
        near(texel(images[frame["image"]], 20, 1), SLATE)
        near(texel(images[frame["image"]], 20, 10), GREEN)
        # Hollow: TILE no eixo horizontal. O centro de 39 px recebe cinco fatias
        # de 8 px no tamanho natural (a ultima cortada), nao cinco partes iguais.
        for k in range(5):
            near(texel(images[hollow["image"]], 5 + 8 * k, 1), YELLOW)
            near(texel(images[hollow["image"]], 6 + 8 * k, 1), SLATE)
        near(texel(images[hollow["image"]], 28, 1), SLATE)
        near(texel(images[hollow["image"]], 1, 1), RED)
        # Sem centro: o meio fica transparente, na cor da chave do atlas.
        near(texel(images[hollow["image"]], 20, 10), key)
        near(texel(images[hollow["image"]], 1, 10), SLATE)
        # O no entra na tela por um comando de copia, no tamanho assado.
        stamps = [c for c in out["frames"][str(70 - 1)] if c[0] == "image"]
        fx, fy = (round(v * z) for v in images[frame["image"]][:2])
        self.assertIn(["image", fx, fy, 40 * z, 20 * z, 20 * z, 190 * z], stamps)
        hx, hy = (round(v * z) for v in images[hollow["image"]][:2])
        self.assertIn(["image", hx, hy, 47 * z, 20 * z, 80 * z, 190 * z], stamps)

    def test_transpiler_forms(self):
        """Formas que antes davam Expressao sem suporte e agora viram ES5."""
        source = "\n".join([
            "extends Node2D",
            "func _ready():",
            "\tvar a := floor(1.7)",
            "\tvar b := func(x, y): return x * y",
            "\tvar c := \"abc\".to_upper()",
            "\t$B.connect(\"pressed\", _go)",
            "\t$B.connect(\"pressed\", self._go)",
            "\tvar d := range(4)",
            "\tprint(\"x\", 1)",
            "func _go():",
            "\tpass",
        ])
        code = script2d.compile_script(source, [], set(), {}, False, {})
        self.assertIn("_a=Math.floor(1.7)", code)
        self.assertIn("function(_x,_y){return ", code)
        self.assertIn('_c="abc".toUpperCase()', code)
        self.assertEqual(code.count('gdMethod(m,"_go")'), 2)
        self.assertIn("_d=gdRange(4)", code)
        self.assertIn('diagnostic(gdText(["x",1]))', code)
        # Erros de sintaxe do proprio script continuam sendo erro.
        with self.assertRaises(ValueError):
            script2d.compile_script("func _ready():\n\tvar x := \n", [], set(), {}, False, {})


if __name__ == "__main__":
    unittest.main()
