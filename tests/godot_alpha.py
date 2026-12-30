"""Compare translucent textures and scripted tint changes with Godot."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image

from godot_theme import ROOT, rgb565, verify


def compare(out, board=None):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"
        shutil.copytree(ROOT / "tests/fixtures/alpha", src, ignore=shutil.ignore_patterns(".godot"))
        godot = [os.environ.get("GODOT", "godot"), "--path", src]
        subprocess.run([*godot, "--headless", "--import"], check=True, timeout=90)
        subprocess.run([
            *godot, "--rendering-method", "gl_compatibility", "--audio-driver", "Dummy",
            "--script", Path(__file__).resolve().with_suffix(".gd"), "--", out,
        ], check=True, timeout=45)
        verify("alpha", src, work)
        shutil.copyfile(work / "app.zip", out / "alpha.zip")
        for state in ("normal", "cool"):
            raw = np.fromfile(work / (state + ".raw"), dtype=">u2").reshape(600, 1024)
            image = np.stack([(raw >> 11) * 255 // 31, ((raw >> 5) & 63) * 255 // 63,
                              (raw & 31) * 255 // 31], axis=2)
            Image.fromarray(image.astype(np.uint8)).save(out / (state + ".png"))
            oracle = np.asarray(Image.open(out / ("godot-" + state + ".png")).convert("RGB"))
            # Isolate the overlapping lights, illustration and shadow from fonts.
            delta = np.abs(image.astype(int) - oracle)[68:532, 56:516]
            print(state, delta.mean(), (delta.max(axis=2) > 24).mean())
            assert delta.mean() < 7 and (delta.max(axis=2) > 24).mean() < 0.01
            if board:
                delta = raw != rgb565(board / (state + ".png"))
                print("S31 vs APP1", state, delta.sum())
                assert not delta.any()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--board", type=Path)
    args = parser.parse_args()
    compare(args.output.resolve(), args.board)
