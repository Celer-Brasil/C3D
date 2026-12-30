"""Compare each TextureRect stretch mode before and after a live layout change."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image

from godot_theme import ROOT, rgb565, verify


def compare(out, board=None, linear=False):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"
        shutil.copytree(ROOT / "tests/fixtures/texture_rect", src, ignore=shutil.ignore_patterns(".godot"))
        if linear:
            # The root overrides the viewport, and one panel opts back out.
            scene = src / "main.tscn"
            scene.write_text(scene.read_text().replace("texture_filter = 1", "texture_filter = 2")
                             .replace('parent="Fit"]\noffset_right', 'parent="Fit"]\ntexture_filter = 1\noffset_right'))
        godot = [os.environ.get("GODOT", "godot"), "--path", src]
        subprocess.run([*godot, "--headless", "--import"], check=True, timeout=90)
        subprocess.run([
            *godot, "--rendering-method", "gl_compatibility", "--audio-driver", "Dummy",
            "--script", Path(__file__).resolve().with_suffix(".gd"), "--", out,
        ], check=True, timeout=45)
        verify("texture_rect", src, work)
        shutil.copyfile(work / "app.zip", out / "texture_rect.zip")
        for state in ("normal", "adjusted"):
            raw = np.fromfile(work / (state + ".raw"), dtype=">u2").reshape(600, 1024)
            image = np.stack([(raw >> 11) * 255 // 31, ((raw >> 5) & 63) * 255 // 63,
                              (raw & 31) * 255 // 31], axis=2)
            Image.fromarray(image.astype(np.uint8)).save(out / (state + ".png"))
            diff = raw != rgb565(out / ("godot-" + state + ".png"))
            # Compare the eight panels including their margins, independently
            # of the font rasterizer. GPU nearest ties may differ by one row.
            for i in range(8):
                x, y = 24 + i % 4 * 248, 24 + i // 4 * 284
                errors = diff[y:y + 224, x:x + 232].sum()
                print(state, i, errors)
                if linear and i != 4:
                    # GPU filtering precedes 565 quantization. Bound mean channel
                    # error on edges so flat colors cannot hide nearest sampling.
                    roi = np.s_[y:y + 224, x:x + 232]
                    with Image.open(out / ("godot-" + state + ".png")) as ref:
                        rgb = np.asarray(ref.convert("RGB"), dtype=int)[roi]
                    edges = np.abs(np.diff(rgb, axis=1)).max(axis=2) > 10
                    err = np.abs(rgb - image[roi])[:, 1:][edges].mean()
                    print("edge MAE", err)
                    assert err < 8, (state, i, err)
                else:
                    assert errors <= 232, (state, i, errors)
            if board:
                delta = raw != rgb565(board / (state + ".png"))
                print("S31 vs APP1", state, delta.sum())
                assert not delta.any()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--board", type=Path)
    parser.add_argument("--linear", action="store_true")
    args = parser.parse_args()
    compare(args.output.resolve(), args.board, args.linear)
