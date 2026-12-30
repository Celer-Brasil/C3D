"""Prepare a standalone CLRN benchmark for an S31 with microSD."""

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native as native  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", action="store_true")
    parser.add_argument("--verify-contacts", action="store_true", help="Compare Bullet and dual-core SIMD on S31")
    parser.add_argument("--short", action="store_true")
    parser.add_argument("--min", type=int, default=8)
    parser.add_argument("--max", type=int, default=256)
    parser.add_argument("--modes", type=int, nargs="+", choices=[2, 3, 0], default=[2, 3, 0])
    args = parser.parse_args()
    if not 1 <= args.min <= args.max <= 500:
        parser.error("Use de 1 a 500 corpos por dimensão")
    app = native.CACHE / "C3DPhysics"
    app.mkdir(exist_ok=True, parents=True)
    engines = ["box2d", "bullet"]
    native.build(engines, app / "world.bin")
    native.licenses(engines, app)
    shutil.copyfile(native.HERE / "bridge.js", app / "bridge.js")
    shutil.copyfile(Path(__file__).with_suffix(".js"), app / "main.js")
    config = dict(
        warmup=500 if args.short else 5000,
        duration=2500 if args.short else 60000,
        min=args.min,
        max=args.max,
        modes=[] if args.verify_contacts else args.modes,
        verifyContacts=args.verify_contacts,
        serial=args.serial,
    )
    (app / "bench.js").write_text("module.exports=" + json.dumps(config) + ";\n")
    (app / "app.json").write_text(
        json.dumps(
            dict(
                name=app.name,
                packageName="local.c3d.physics",
                version="0.1.0",
                api=62,
                type="App",
                category="Utility",
                author="C3D",
                description="Benchmark da física. Dois dedos para sair.",
                boards=["guition-s31"],
                requires=["psram", "native"],
                permissions=[],
                topbar=False,
            )
        )
    )
    print(app)


if __name__ == "__main__":
    main()
