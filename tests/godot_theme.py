"""Compare a Godot reference with APP1 screenshots and optional S31 captures."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

if __package__:
    from .godot_aot import ROOT, verify
else:
    from godot_aot import ROOT, verify


def rgb565(path):
    with Image.open(path) as image:
        assert image.size == (1024, 600)
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint16)
    return (rgb[:, :, 0] >> 3) << 11 | (rgb[:, :, 1] >> 2) << 5 | (rgb[:, :, 2] >> 3)


def rgb_error(frame, target, region):
    def channels(buf):
        v = buf[region].astype(np.int32)
        return np.stack([(v >> 11) * 8, ((v >> 5) & 63) * 4, (v & 31) * 8])

    return abs(channels(frame) - channels(target)).sum()


def compare(output, board):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"
        shutil.copytree(
            ROOT / "tests/fixtures/theme", src, ignore=shutil.ignore_patterns(".godot")
        )
        godot = [os.environ.get("GODOT", "godot"), "--path", src]
        subprocess.run([*godot, "--headless", "--import"], check=True, timeout=90)
        reference = output / "godot.png"
        selected = output / "godot-active.png"
        departed = output / "godot-departed.png"
        subprocess.run(
            [
                *godot,
                "--rendering-method",
                "gl_compatibility",
                "--audio-driver",
                "Dummy",
                "--script",
                Path(__file__).resolve().with_suffix(".gd"),
                "--",
                reference,
                departed,
                selected,
            ],
            check=True,
            timeout=45,
        )
        verify("theme", src, work)
        shutil.copy2(work / "app.zip", output / "theme.zip")
        for state in ["normal", "down", "active", "departed"]:
            frame = np.fromfile(work / (state + ".raw"), dtype=">u2").reshape(600, 1024)
            data = np.stack(
                [
                    v * 255 // m
                    for v, m in [
                        (frame >> 11, 31),
                        ((frame >> 5) & 63, 63),
                        (frame & 31, 31),
                    ]
                ],
                axis=2,
            )
            Image.fromarray(data.astype(np.uint8)).save(output / (state + ".png"))
            if state != "down":
                # Info has two explicit lines, a negative shadow offset and
                # changing text. Check the halo as well as the glyphs.
                region = np.s_[232:304, 605:953]
                ref = {"normal": reference, "active": selected, "departed": departed}[state]
                target = rgb565(ref)
                error = rgb_error(frame, target, region)
                print(f"Info ({state}), erro absoluto RGB acumulado: {error}")
                assert error < 400000
            if state in ("normal", "active"):
                # Compare the icons separately from the captions. A missing or
                # misplaced glyph affects too few pixels to fail the full frame.
                for name, region in [
                    ("compass", np.s_[375:403, 644:672]),
                    ("sail", np.s_[453:481, 876:904]),
                ]:
                    error = rgb_error(frame, target, region)
                    assert error < 8000, (name, state, error)
                # Also catch text centered across the whole button, overlapping
                # a left or right icon instead of using the remaining space.
                for y in (358, 436):
                    error = rgb_error(frame, target, np.s_[y:y+62, 612:936])
                    assert error < 120000, (state, y, error)
            if state == "normal":
                diff = frame != target
                print(
                    f"Godot vs APP1: {diff.sum()} / {diff.size} pixels diferentes em RGB565"
                )
                # Include a separate text crop. Flat background alone can hide missing text.
                assert diff.mean() < 0.03 and diff[144:305, 610:969].mean() < 0.16
                # A partially covered pixel may be very close to the reference
                # even if it is not an exact match. Measure the button separately.
                error = rgb_error(frame, target, np.s_[358:420, 612:936])
                print(f"Mostrar rota, erro absoluto RGB acumulado: {error}")
            if state == "active":
                # Probe both sides of all four expanded edges, outside the text.
                for x, y in [(604, 389), (605, 389), (940, 389), (941, 389),
                             (780, 354), (780, 355), (780, 421), (780, 422)]:
                    assert frame[y, x] == target[y, x], (x, y, frame[y, x], target[y, x])
            if state == "departed":
                bar = np.s_[370:408, 612:936]
                expected = target[bar]
                actual = frame[bar]
                # Check the extent of the fill separately from the caption.
                assert np.array_equal(actual[19, 16:128], expected[19, 16:128])
                assert (actual[:, 130:194] > 0x7fff).sum() > 100
                assert (actual[:, 130:194] != expected[:, 130:194]).mean() < 0.18
                print("ProgressBar Godot vs APP1:", np.count_nonzero(actual != expected), "/", actual.size)
            if board and state != "down":
                diff = frame != rgb565(board / ("board-" + state + ".png"))
                print(f"S31 vs APP1 ({state}): {diff.sum()} pixels diferentes")
                assert not diff.any()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--board", type=Path, help="Pasta das capturas RGB565 da S31 em PNG"
    )
    args = parser.parse_args()
    compare(args.output.resolve(), args.board)
