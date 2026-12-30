"""Compare NinePatchRect or stretched TextureProgressBar layers with Godot."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image

from godot_theme import ROOT, rgb565, verify


def compare(out, board=None, *, gauge=False):
    fixture = "gauge" if gauge else "nine_patch"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"
        shutil.copytree(ROOT / "tests/fixtures" / fixture, src, ignore=shutil.ignore_patterns(".godot"))
        godot = [os.environ.get("GODOT", "godot"), "--path", src]
        subprocess.run([*godot, "--headless", "--import"], check=True, timeout=90)
        subprocess.run([
            *godot, "--rendering-method", "gl_compatibility", "--audio-driver", "Dummy",
            "--script", Path(__file__).resolve().with_suffix(".gd"), "--", out,
        ], check=True, timeout=45)
        verify(fixture, src, work)
        shutil.copyfile(work / "app.zip", out / (fixture + ".zip"))
        for state in ("normal", "adjusted"):
            raw = np.fromfile(work / (state + ".raw"), dtype=">u2").reshape(600, 1024)
            image = np.stack([(raw >> 11) * 255 // 31, ((raw >> 5) & 63) * 255 // 63,
                              (raw & 31) * 255 // 31], axis=2)
            Image.fromarray(image.astype(np.uint8)).save(out / (state + ".png"))
            oracle = np.asarray(Image.open(out / ("godot-" + state + ".png")).convert("RGB"))
            # Include the old bounds when a panel shrinks. Each region includes
            # its four corners, edges and center, independently of the fonts.
            delta = np.abs(image.astype(int) - oracle)
            if gauge:
                # Four directions, tiny fills, a natural-size icon and a
                # runtime resize. Compare the cleared area of the old bar too.
                for x, y, w, h in [
                    (42, 130, 580, 60), (42, 244, 580, 60),
                    (720, 130, 72, 400), (866, 130, 76, 404),
                    (42, 358, 580, 60), (42, 472, 56, 52),
                ]:
                    area = delta[y:y + h, x:x + w]
                    print(state, x, y, round(area.mean(), 3), area.max())
                    assert area.mean() < 5 and area.max() <= 20
            else:
                for i in range(9):
                    x, y = 42 + i % 3 * 320, 110 + i // 3 * 154
                    patch = delta[y:y + 132, x:x + 296]
                    errors = (patch.max(axis=2) > 20).sum()
                    print(state, i, round(patch.mean(), 3), errors)
                    assert patch.mean() < 5 and errors < 132, (state, i, errors)
                # A dynamically constructed panel has no scene defaults. Its
                # minimum is taller than the requested 35-pixel height.
                swatch = delta[20:84, 468:640]
                assert swatch.mean() < 5 and (swatch.max(axis=2) > 20).sum() < 64
            if board:
                delta = raw != rgb565(board / (state + ".png"))
                print("S31 vs APP1", state, delta.sum())
                assert not delta.any()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--board", type=Path)
    parser.add_argument("--gauge", action="store_true", help="Testar TextureProgressBar")
    args = parser.parse_args()
    compare(args.output.resolve(), args.board, gauge=args.gauge)
