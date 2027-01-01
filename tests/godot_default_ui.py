"""Controles padrões do Godot sem Theme: perfil ES5 e APP1 contra a referência do Godot.

O tema padrão do Godot 4 é semitransparente. No perfil ES5 o painel virava um
retângulo #1a1a1a opaco e os botões sumiam; no APP1 a mistura RGB565 truncada
escurecia cada camada e o HSlider ignorava o tema. O teste compara a prévia ES5 e
os quadros do C++ no PC com a captura do Godot, antes e depois de alterar o estado.

    xvfb-run -a -s '-screen 0 1024x600x24' .venv/bin/python tests/godot_default_ui.py build/ui-padrao
"""

import argparse
import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

if __package__:
    from .godot_aot import ROOT, verify
else:
    from godot_aot import ROOT, verify
    sys.path.insert(0, str(ROOT))
from tests import es5_reference as build2d  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/default_ui"
GODOT = os.environ.get("GODOT", "godot")
# Erro absoluto médio por canal (escala de 8 bits) admitido em cada controle.
# O texto pesa nos botões: a fonte do APP1 não é a do Godot. O desabilitado
# mistura duas camadas semitransparentes em 5 bits por canal e admite um pouco mais.
LIMITS = {"Frame": 3, "Start": 6, "Exit": 8, "Health": 6, "Volume": 8, "Sep": 2}


def rgb565(path):
    with Image.open(path) as image:
        assert image.size == (1024, 600), (path, image.size)
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint16)
    return (rgb[:, :, 0] >> 3) << 11 | (rgb[:, :, 1] >> 2) << 5 | (rgb[:, :, 2] >> 3)


def channels(frame, rect=None):
    part = frame.astype(np.int32) if rect is None else frame[rect].astype(np.int32)
    return np.stack([(part >> 11) * 8, ((part >> 5) & 63) * 4, (part & 31) * 8])


def error(frame, target, rect):
    """Média do erro absoluto por pixel e canal dentro do retângulo do controle."""
    x, y, w, h = (int(round(v)) for v in rect)
    region = np.s_[y : y + h, x : x + w]
    return float(np.abs(channels(frame, region) - channels(target, region)).mean())


def raw_frame(path):
    frame = np.fromfile(path, dtype=">u2").reshape(600, 1024)
    data = np.stack(
        [v * 255 // m for v, m in [(frame >> 11, 31), ((frame >> 5) & 63, 63), (frame & 31, 31)]], axis=2
    )
    return frame, Image.fromarray(data.astype(np.uint8))


def reference(src, output):
    """Captura do Godot antes e depois do estado alterado, com os retângulos dos controles."""
    godot = [GODOT, "--path", str(src)]
    subprocess.run([*godot, "--headless", "--import"], check=True, capture_output=True, timeout=180)
    subprocess.run(
        [*godot, "--rendering-method", "gl_compatibility", "--audio-driver", "Dummy", "--script",
         Path(__file__).with_suffix(".gd"), "--", output / "godot.png", output / "rects.json",
         output / "godot-toggled.png"],
        check=True, capture_output=True, timeout=120,
    )
    rects = json.loads((output / "rects.json").read_text())
    return {name.rsplit("/", 1)[-1]: rect for name, rect in rects.items()}


def es5(src, work, output):
    """Prévia do perfil ES5 e os comandos com o alfa que chega ao System.setAlpha."""
    canvas = work / "canvas.json"
    proc = subprocess.run(
        [GODOT, "--headless", "--path", str(src), "-s", ROOT / "platforms/godot/scene2d.gd", "--",
         "res://main.tscn", canvas], capture_output=True, text=True, timeout=180)
    assert "ERROR:" not in proc.stdout, proc.stdout[-2000:]
    data = json.loads(canvas.read_text())
    assert not data.get("errors"), data.get("errors")
    assert data["size"] == [1024, 600], data["size"]  # escala 1: os retângulos são os do Godot
    captured = {}
    real = build2d.preview

    def preview(app, built, ms, dest):
        real(app, built, ms, output / "es5.png")
        captured["commands"] = json.loads(subprocess.run(
            ["node", ROOT / "tests/default_ui_driver.js", app], check=True, capture_output=True, text=True,
            timeout=60).stdout)

    args = argparse.Namespace(project=src, scene="res://main.tscn", native_app=False, gdnc=None, godot=GODOT,
                              ms=0, store_zip=False, s31_zip=None, check=False, preview=True, deploy=None)
    with mock.patch.object(build2d, "preview", preview), contextlib.redirect_stdout(io.StringIO()):
        build2d.build(data, args)
    return captured["commands"]


def matching(commands, kind, x, y, w, h, radius=None):
    """Comandos `kind` exatamente sobre um retângulo, com o raio esperado."""
    return [c for c in commands if c[0] == kind and (radius is None or c[5] == radius)
            and all(abs(a - b) < 1e-6 for a, b in zip(c[1:5], (x, y, w, h)))]


def stamped(commands, x, y, w, h):
    """Uma imagem do atlas copiada com este tamanho para este destino: [image, sx, sy, w, h, x, y]."""
    return [c for c in commands if c[0] == "image" and all(
        abs(a - b) < 1e-6 for a, b in zip(c[3:7], (w, h, x, y)))]


def check_es5(commands, rects):
    def box(name):
        return [int(round(v)) for v in rects[name]]

    # Painel 60%, botão 60%, desabilitado 30%: nenhum retângulo opaco escuro.
    x, y, w, h = box("Frame")
    assert matching(commands, "round", x, y, w, h, 3)[0][7] == 153
    for name, alpha in (("Start", 153), ("Exit", 77)):
        x, y, w, h = box(name)
        assert matching(commands, "round", x, y, w, h, 3)[0][7] == alpha, name
        assert not matching(commands, "rect", x, y, w, h), name
    # Barra: fundo 30% até o valor. O preenchimento branco 40% do tema entra opaco,
    # já achatado sobre o fundo da própria barra, sem depender de System.setAlpha.
    x, y, w, h = box("Health")
    assert matching(commands, "round", x, y, w, h, 6)[0][7] == 77
    fill = matching(commands, "round", x, y, int(w * 0.4), h, 6)[0]
    assert len(fill) == 7 and fill[6] == 0x7BEF, fill  # opaco: sem alfa; (126, 126, 126)
    # Slider do tema: trilho e área com raio, o grabber como imagem na posição do valor.
    x, y, w, h = box("Volume")
    assert matching(commands, "round", x, y + 4, w, 8, 4)
    assert matching(commands, "round", x, y + 4, (w - 16) * 0.6 + 8, 8, 4)
    # O destino passa por Math.round, como a cópia do sprite.
    assert stamped(commands, math.floor(x + (w - 16) * 0.6 + 0.5), y, 16, 16)
    # Traço de 1 px do StyleBoxLine na terceira linha de um controle de 4 px, como no Godot.
    x, y, w, h = box("Sep")
    assert ["rect", x, y + 2, w, 1, 0x8410] in commands, [c for c in commands if c[0] == "rect"]
    # A caixa do CheckBox (16 px) fica à esquerda, com o texto depois dela e da
    # separação h_separation; o interruptor do CheckButton (32 px) fica à direita.
    x, y, w, h = box("Sound")
    top = math.floor(rects["Sound"][1] + (h - 16) / 2 + 0.5)
    assert stamped(commands, x, top, 16, 16)
    text = [c for c in commands if c[0] == "text" and c[1] == "Som"]
    assert text and x + 16 < text[0][2] < x + 24, text
    x, y, w, h = box("Vibration")
    top = math.floor(rects["Vibration"][1] + (h - 16) / 2 + 0.5)
    assert stamped(commands, x + w - 32, top, 32, 16)
    text = [c for c in commands if c[0] == "text" and c[1] == "Vibração"]
    assert text and abs(text[0][2] - x) < 1e-6, text


def check_pixels(es5_png, godot_png, rects):
    """Pontos planos dos controles: a mistura do ES5 precisa chegar perto do Godot."""
    es5 = np.asarray(Image.open(es5_png).convert("RGB"), dtype=np.int32)
    godot = np.asarray(Image.open(godot_png).convert("RGB"), dtype=np.int32)

    def point(name, dx, dy):
        x, y, w, h = rects[name]
        return int(x + dx), int(y + dy)

    samples = {
        "fundo": (8, 8),
        # Abaixo do separador não há controle: é só o painel sobre o fundo.
        "painel": point("Frame", 500, 400),
        "botão": point("Start", 10, rects["Start"][3] / 2),
        "desabilitado": point("Exit", 10, rects["Exit"][3] / 2),
        "preenchimento": point("Health", 20, rects["Health"][3] / 2),
        "trilho": point("Volume", rects["Volume"][2] - 20, rects["Volume"][3] / 2),
    }
    for name, (x, y) in samples.items():
        assert np.abs(es5[y, x] - godot[y, x]).max() <= 8, (name, es5[y, x], godot[y, x])
    # Antes o painel era #1a1a1a opaco sobre o fundo: nunca mais pode ser um quadrado escuro.
    assert es5[samples["painel"][1], samples["painel"][0]].min() >= 36


def check_app1(work, output, rects):
    for state, name in (("normal", "godot.png"), ("toggled", "godot-toggled.png")):
        frame, image = raw_frame(work / f"{state}.raw")
        image.save(output / f"app1-{state}.png")
        target = rgb565(output / name)
        for control, limit in LIMITS.items():
            measured = error(frame, target, rects[control])
            print(f"APP1 ({state}) {control}: erro absoluto médio por canal {measured:.2f}")
            assert measured <= limit, (state, control, measured, limit)
        # Depois do toque, o ícone marcado e o texto branco do estado pressionado
        # aparecem nos dois toggles, como no Godot. O texto normal é #dfdfdf
        # (216 em RGB565); só o pressionado passa de 240.
        for control in ("Sound", "Vibration"):
            x, y, w, h = (int(round(v)) for v in rects[control])
            region = np.s_[y : y + h, x : x + w]
            bright = int((channels(frame, region).max(axis=2) > 240).sum())
            expected = int((channels(target, region).max(axis=2) > 240).sum())
            if state == "toggled":
                assert bright > 20 and abs(bright - expected) <= 0.5 * expected + 40, (control, bright, expected)
            else:
                assert bright < 20, (control, bright)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"
        shutil.copytree(FIXTURE, src, ignore=shutil.ignore_patterns(".godot"))
        rects = reference(src, output)
        check_es5(es5(src, work, output), rects)
        check_pixels(output / "es5.png", output / "godot.png", rects)
        print("ES5: comandos com o alfa do tema e pixels planos conferem com o Godot")
        verify("default_ui", src, work)
        check_app1(work, output, rects)
    print(f"APP1 OK tema padrão: {len(LIMITS)} controles em dois estados")


if __name__ == "__main__":
    main()
