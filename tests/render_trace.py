"""Instrument the C++ renderer at 50 Hz for physics, visibility and joint regression tests."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.build import package


def commands(warm, trace):
    yield "1 0"  # SetPack
    if warm:
        yield "-1 -1 2"
    if not trace:
        yield "-1 0 0"
    origin = None
    dragged = False
    for i, point in enumerate(trace):
        axes = 0
        dt = 20
        if point is None:
            if origin and not dragged and i - start <= 15:
                dt |= 65536
            origin = None
        elif origin is None:
            origin, start, dragged = point, i, False
        else:
            dx, dy = point[0] - origin[0], point[1] - origin[1]
            if dx * dx + dy * dy > 64:
                dragged = True
                scale = 32767 / max(72, math.hypot(dx, dy))
                axes = (math.floor(dx * scale + .5) & 65535) | (math.floor(dy * scale + .5) << 16)
        yield f"-1 {dt} {axes}"


def main(work):
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("scene", nargs="?", default="res://farol.tscn")
    parser.add_argument("--ms", default="0")
    args = parser.parse_args()
    desc = work / "scene.json"
    subprocess.run(["godot", "--headless", "--path", args.project, "-s", Path(__file__).with_suffix(".gd"),
                    "--", args.scene, desc], check=True, timeout=30)
    scene = json.loads(desc.read_text())
    app = work / scene["name"]
    app.mkdir()
    code = package(scene, app)
    (work / "behaviors.inc").write_text(code)
    exe = work / "replay"
    subprocess.run(["c++", "-std=c++17", "-O2", "-I", work, ROOT / "platforms/godot/preview.cpp", "-o", exe],
                   check=True)
    path = os.environ.get("C3D_TOUCH_TRACE")
    trace = json.loads(Path(path).read_text()) if path else []
    data = "\n".join(commands("#define C3D_WARM_LAYER" in code, trace))
    frame = work / "frame.ppm"
    subprocess.run([exe, app / "models.bin", frame, args.ms], input=data, text=True, check=True)
    dest = ROOT / "build/godot"
    dest.mkdir(parents=True, exist_ok=True)
    with Image.open(frame) as image:
        image.save(dest / (app.name + ".png"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder))
