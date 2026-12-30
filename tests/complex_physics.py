"""Compare the same exported fixture against both Godot 4.8 physics backends."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native  # noqa: E402


def repeat_column(project):
    """Change the body IDs and world origins without changing the local geometry."""
    scene = project / "world.tscn"
    source = scene.read_text()
    header = source[:source.index('[node name="RampBase2"')]
    column = source[source.index('[node name="Deck3"'):source.index('[node name="Dock2"')]
    names = re.compile(r'"(Deck3|Foot3|Core3|Neck3|Crown3)"')
    height = re.compile(r"(position = Vector3\([^,]+,)([^,]+)")
    base = float(height.search(column)[2])
    copies = []
    for i in range(8):
        renamed = names.sub(lambda m: f'"{m[1]}_{i}"', column)
        copies.append(height.sub(lambda m: f"{m[1]}{float(m[2]) - base - 10*i}", renamed))
    scene.write_text(header + "".join(copies))


def check(folder, addon, engine, board, suite, extra_settings=""):
    fixture = {"columns": "support", "middle": "branch"}.get(suite, suite)
    package = f"G{fixture.capitalize()}Lab"
    script = "coupled" if fixture in ("support", "branch") else fixture
    project = folder / "project"
    shutil.copytree(
        ROOT / f"tests/fixtures/{fixture}_physics",
        project,
        ignore=shutil.ignore_patterns(".godot"),
    )
    if suite == "columns":
        repeat_column(project)
    elif suite == "middle":
        shutil.copyfile(project / "middle/world.gd", project / "world.gd")
    settings = project / "project.godot"
    settings.write_text(
        settings.read_text().replace(
            "[physics]", f'[physics]\n3d/physics_engine="{engine}"\n{extra_settings}'
        )
    )
    reference = subprocess.run(
        [
            os.getenv("GODOT", "godot"),
            "--headless",
            "--fixed-fps",
            "60",
            "--path",
            project,
            "-s",
            ROOT / f"tests/{script}_reference.gd",
        ],
        text=True,
        capture_output=True,
        check=True,
        timeout=45,
    )
    if "ERROR:" in reference.stderr:
        raise ValueError(reference.stderr)
    rows = reference.stdout.splitlines()
    oracle = folder / "reference.json"
    oracle.write_text(
        json.dumps(
            {
                "engine": engine,
                "suite": suite,
                "faces": "enable_ray_cast_face_index=true" in extra_settings,
                "steps": [
                    json.loads(line[5:]) for line in rows if line.startswith("STEP ")
                ],
                "cases": [
                    json.loads(line[5:]) for line in rows if line.startswith("CASE ")
                ],
            }
        )
    )
    archive = folder / "app.zip"
    subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", project, "--zip", archive],
        check=True,
        timeout=240,
    )
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    subprocess.run(
        [
            "node",
            ROOT / "tests/complex_physics.js",
            folder / package,
            addon,
            oracle,
        ],
        check=True,
        timeout=30,
    )

    if board:
        target = board / engine.replace(" ", "") / package
        shutil.copytree(folder / package, target, dirs_exist_ok=True)
        shutil.copyfile(ROOT / "tests/complex_check.js", target / "complex_check.js")
        main = target / "main.js"
        source = main.read_text()
        setup = '        tree=require("tree")(data,Storage);\n'
        marker = "            last=now;\n"
        assert source.count(setup) == source.count(marker) == 1
        source = source.replace(
            setup,
            setup
            + "        var reference=JSON.parse("
            + json.dumps(oracle.read_text())
            + '),report=require("complex_check")(tree.current_scene,reference);\n',
        )
        probe = (ROOT / "tests/complex_s31.js").read_text()
        main.write_text(source.replace(marker, marker + probe))
        print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--s31", type=Path, help="Write diagnostic apps for both physics engines"
    )
    scenes = parser.add_mutually_exclusive_group()
    scenes.add_argument(
        "--support", action="store_true", help="Run slopes, ledges, stacks and impacts"
    )
    scenes.add_argument(
        "--coupled", action="store_true", help="Run the chain and friction scene"
    )
    scenes.add_argument(
        "--branch", action="store_true", help="Run multi-support stacks, deep contacts and body recreation"
    )
    args = parser.parse_args()
    suite = next((name for name in ("support", "branch", "coupled") if getattr(args, name)), "complex")
    with tempfile.TemporaryDirectory() as tmp:
        addon = Path(tmp) / "world.node"
        build_native.build(["box2d", "bullet"], addon, host=True)
        for engine in ["GodotPhysics3D", "Jolt Physics"]:
            check(Path(tmp) / engine.replace(" ", ""), addon, engine, args.s31, suite)
            if args.branch:
                check(
                    Path(tmp) / ("Middle" + engine.replace(" ", "")),
                    addon,
                    engine,
                    args.s31 / "middle" if args.s31 else None,
                    "middle",
                )
        if args.support:
            check(Path(tmp) / "Columns", addon, "Jolt Physics", None, "columns")
        # Also verify non-default projection settings and optional face indices.
        check(
            Path(tmp) / "JoltFaces",
            addon,
            "Jolt Physics",
            None,
            suite,
            "jolt_physics_3d/queries/enable_ray_cast_face_index=true\n"
            "jolt_physics_3d/simulation/position_steps=3\n"
            "jolt_physics_3d/simulation/baumgarte_stabilization_factor=0.1",
        )
