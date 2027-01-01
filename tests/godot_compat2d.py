"""Paridade do perfil 2D ES5: quadros de sprite, região, offset, Panel e ProgressBar.

O mesmo Godot headless alimenta o build2d.py; o runtime exportado roda no Node
com uma tela que só grava os comandos. As asserções comparam o que a S31 desenha.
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
import wave
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import es5_reference as build2d  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/compat2d"
GODOT = os.environ.get("GODOT", "godot")
COLORS = [(220, 40, 40), (40, 200, 60), (40, 80, 220), (230, 210, 50)]  # quadros 0..3 da folha


def rgb565(color):
    r, g, b = (round(c * 255) for c in color)
    return r >> 3 << 11 | g >> 2 << 5 | b >> 3


@unittest.skipUnless(shutil.which(GODOT) and shutil.which("node"), "Godot ou Node ausente")
class Compat2DTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        self.project = folder / "project"
        shutil.copytree(FIXTURE, self.project, ignore=shutil.ignore_patterns(".godot"))
        # Folha 4 x 1 com um quadro de cor cheia por frame.
        sheet = Image.new("RGB", (64, 16))
        for i, color in enumerate(COLORS):
            sheet.paste(color, (16 * i, 0, 16 * i + 16, 16))
        sheet.save(self.project / "sheet.png")
        # Um efeito curto: PCM 16 bits, 8 kHz, mono, 100 ms.
        with wave.open(str(self.project / "blip.wav"), "wb") as clip:
            clip.setparams((1, 2, 8000, 0, "NONE", ""))
            clip.writeframes(b"\x00\x10" * 800)
        canvas = folder / "canvas.json"
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "--import"], capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:])
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "-s", ROOT / "platforms/godot/scene2d.gd", "--",
                               "res://main.tscn", canvas], capture_output=True, text=True, timeout=180)
        self.assertNotIn("ERROR:", proc.stdout, proc.stdout[-2000:])
        self.assertTrue(canvas.is_file(), proc.stdout[-2000:])
        self.data = json.loads(canvas.read_text())
        self.assertEqual(self.data.get("errors", []), [], self.data.get("errors"))

    def render(self, ms=200):
        captured = {}

        def preview(app, data, ms, dest):
            with tempfile.TemporaryDirectory() as tmp:
                for name in ("tree.js", "draw.js", "scenes.js"):
                    shutil.copy2(app / name, tmp)
                shutil.copy2(ROOT / "tests/compat2d_driver.js", tmp)
                out = subprocess.run(["node", Path(tmp) / "compat2d_driver.js", tmp], capture_output=True, text=True,
                                     check=True, timeout=60)
                captured.update(json.loads(out.stdout))
                captured["wavs"] = {f.name: f.read_bytes() for f in app.glob("sfx*.wav")}

        args = argparse.Namespace(project=self.project, scene="res://main.tscn", native_app=False, gdnc=None, godot=GODOT,
                                  ms=ms, store_zip=False, s31_zip=None, check=False, preview=True, deploy=None)
        captured["log"] = io.StringIO()
        with mock.patch.object(build2d, "preview", preview), contextlib.redirect_stdout(captured["log"]):
            build2d.build(self.data, args)
        return captured

    def test_frames_region_offset_panel_and_bar(self):
        out = self.render()
        z = out["scale"]
        images = out["images"]

        def stamped(center, index, offset=(0, 0)):
            """O comando de copia do sprite centrado em `center`, na escala da S31."""
            sx, sy, w, h = (round(v * z) for v in images[index])
            return ["image", sx, sy, w, h, center[0] * z - w // 2 + offset[0] * z, center[1] * z - h // 2 + offset[1] * z]

        # Hero: frame 2 escolhido pelo script; o quadro e a terceira imagem da folha.
        hero = out["hero"]
        self.assertEqual((hero["frame"], len(hero["frames"])), (2, 4))
        self.assertNotEqual(hero["frames"][2], hero["frames"][0])
        self.assertIn(stamped((40, 40), hero["frames"][2]), out["commands"])
        # Regiao (48, 0, 16, 16) e o quarto quadro, recortado na exportacao.
        self.assertIn(stamped((120, 40), out["region"]["image"]), out["commands"])
        self.assertEqual(images[out["region"]["image"]][2:], [16, 16])  # so o recorte de 16 x 16
        # Offset em pixels da textura, aplicado antes da escala.
        # Sem regiao nem quadros, a textura inteira; o offset desloca 10 x 4 pixels.
        self.assertEqual(out["shifted"]["offset"], [10, 4])
        self.assertEqual(images[out["shifted"]["image"]], [0, 0, 64, 16])
        self.assertIn(stamped((200, 40), out["shifted"]["image"], (10, 4)), out["commands"])

        # Panel com o fundo e a borda do tema, ja na escala 2x da S31.
        panel, border = rgb565((0.8, 0.1, 0.1)), rgb565((0.1, 0.1, 0.1))
        rects = [c for c in out["commands"] if c[0] == "rect"]
        self.assertIn(["rect", 40 * z, 100 * z, 100 * z, 60 * z, panel], rects)
        self.assertIn(["rect", 40 * z, 100 * z, 100 * z, z, border], rects)  # cada faixa da borda tem 1 px da UI
        # Barra em 75% pelo script: fundo, preenchimento e a porcentagem no centro.
        self.assertEqual(out["bar"]["value"], 75)
        self.assertIn(["rect", 40 * z, 200 * z, 200 * z, 24 * z, rgb565((0.2, 0.2, 0.2))], rects)
        self.assertIn(["rect", 40 * z, 200 * z, 200 * z * 0.75, 24 * z, rgb565((0.1, 0.9, 0.2))], rects)
        self.assertTrue(any(c[0] == "text" and c[1] == "75 %" for c in out["commands"]), out["commands"])

        # AudioStreamPlayer curto: o play() do script enfileira o WAV gerado, no
        # formato que o ES8389 aceita; o no com pitch fica mudo e o build avisa.
        self.assertEqual((out["blip"], out["sounds"]), ("sfx0.wav", ["sfx0.wav"]))
        with wave.open(io.BytesIO(out["wavs"]["sfx0.wav"])) as clip:
            self.assertEqual((clip.getnchannels(), clip.getsampwidth(), clip.getframerate(), clip.getnframes()), (1, 2, 8000, 800))
        self.assertIn("C3D AVISO: High: pitch ou barramento. O nó fica mudo no perfil 2D ES5 da S31.", out["log"].getvalue())
        self.assertIn("C3D: 1 efeitos de áudio curtos para a S31", out["log"].getvalue())


if __name__ == "__main__":
    unittest.main()
