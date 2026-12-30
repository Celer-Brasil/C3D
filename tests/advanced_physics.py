"""Run the same scene in the editor and through the exported Box2D/Bullet bridge."""

import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--s31", type=Path)
    parser.add_argument("--joints", action="store_true")
    args = parser.parse_args()
    suite = "joints" if args.joints else "advanced"
    fixture = "joint_physics" if args.joints else "advanced_physics"
    package = "GJointLab" if args.joints else "GAdvancedLab"
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        project = out / "project"
        shutil.copytree(
            ROOT / "tests/fixtures" / fixture,
            project,
            ignore=shutil.ignore_patterns(".godot"),
        )
        result = subprocess.run(
            [
                os.getenv("GODOT", "godot"),
                "--headless",
                "--fixed-fps",
                "60",
                "--path",
                project,
                "-s",
                ROOT / f"tests/{suite}_reference.gd",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=45,
        )
        if "ERROR:" in result.stderr:
            raise ValueError(result.stderr)
        samples = [
            json.loads(x[4:])
            for x in result.stdout.splitlines()
            if x.startswith("ADV ")
        ]
        print(f"Godot {suite} ({len(samples)} samples)", samples[-1], flush=True)
        archive = out / "advanced.zip"
        subprocess.run(
            [
                sys.executable,
                ROOT / "platforms/godot/export.py",
                project,
                "--zip",
                archive,
            ],
            check=True,
            timeout=240,
        )
        with zipfile.ZipFile(archive) as z:
            z.extractall(out)
        app = out / package
        if not args.joints:
            # The exporter already checks the combined package. A build with
            # only one optional feature can be larger under different flags.
            renderer = (app / "c3d.bin").stat().st_size
            for option in ("vehicles", "deform"):
                binary = out / f"{option}.bin"
                build_native.build(["box2d", "bullet"], binary, **{option: True})
                total = renderer + binary.stat().st_size
                if total > 512 * 1024:
                    raise AssertionError(f"{option} + renderer exceeds 512 KiB ({total} B)")
        addon = out / "world.node"
        build_native.build(
            ["box2d", "bullet"], addon, host=True, vehicles=True, deform=True
        )
        with (ROOT / "docs/godot-physics-coverage.csv").open(encoding="utf-8") as source:
            public = {
                row["classe"]: [m for m in row["metodos_godot"].split() if not m.startswith("_")]
                for row in csv.DictReader(source)
                if "Joint" in row["classe"] or row["classe"] in ("PhysicsServer2D", "PhysicsServer3D")
            }
        subprocess.run(
            [
                "node",
                ROOT / f"tests/{fixture}.js",
                app,
                addon,
                json.dumps(samples),
                json.dumps(public),
            ],
            check=True,
            timeout=30,
        )
        if args.s31:
            target = args.s31 / package
            shutil.copytree(app, target, dirs_exist_ok=True)
            main_js = target / "main.js"
            source = main_js.read_text()
            if args.joints:
                shutil.copyfile(ROOT / "tests/joint_check.js", target / "joint_check.js")
                refs = [{k: v for k, v in row.items() if k != "servers"} for row in samples]
                setup = '        tree=require("tree")(data,Storage);\n'
                assert source.count(setup) == 1
                source = source.replace(
                    setup, setup + '        var reference=' + json.dumps(refs, separators=(",", ":"))
                    + ',report=require("joint_check")(tree.current_scene,reference);\n',
                )
            marker = "            last=now;\n"
            assert source.count(marker) == 1
            probe = (ROOT / f"tests/{suite}_s31.js").read_text()
            main_js.write_text(source.replace(marker, marker + probe))
            print(target)


if __name__ == "__main__":
    main()
