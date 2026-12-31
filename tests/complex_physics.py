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


def capture(project, script, engine, suite, extra_settings, oracle, phase, gap):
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
            *(["--", "--first-swap", str(phase), str(gap)] if phase else []),
        ],
        text=True,
        capture_output=True,
        check=True,
        timeout=45,
    )
    if "ERROR:" in reference.stderr:
        raise ValueError(reference.stderr)
    rows = reference.stdout.splitlines()
    oracle.write_text(
        json.dumps(
            {
                "engine": engine,
                "suite": suite,
                "phase": phase,
                "gap": gap,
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


def support_trials(first, last):
    # Each cycle lasts 20 ticks. Keep the initial sample and the last respawn.
    return [(phase, gap) for gap in range(first, last + 1) for phase in range(2, 21 - gap)]


def check(folder, addon, engine, board, suite, extra_settings="", replay=None, sweep=None):
    fixture = {"columns": "support", "middle": "branch", "repeat": "branch"}.get(suite, suite)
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
    elif suite in ("middle", "repeat"):
        script_name = "repeat.gd" if suite == "repeat" else "world.gd"
        shutil.copyfile(project / "middle" / script_name, project / "world.gd")
    settings = project / "project.godot"
    settings.write_text(
        settings.read_text().replace(
            "[physics]", f'[physics]\n3d/physics_engine="{engine}"\n{extra_settings}'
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
    # Use the same exported code for every phase. Start after the initial
    # sample and leave at least one tick for the final replacement.
    oracle = folder / "reference.json"
    trials = [(0, 1)]
    if suite == "repeat":
        trials = support_trials(1, 18)
        if replay:
            trials = [replay]
        elif sweep:
            trials = support_trials(*sweep)
    board_oracle = folder / "board.json" if suite == "repeat" else oracle
    failed = []
    for phase, gap in trials:
        capture(project, script, engine, suite, extra_settings, oracle, phase, gap)
        if board and (phase, gap) == (replay or (3, 5)):
            shutil.copyfile(oracle, board_oracle)
        result = subprocess.run(
            ["node", ROOT / "tests/complex_physics.js", folder / package, addon, oracle],
            check=not sweep,
            timeout=30,
        )
        if result.returncode:
            failed.append((phase, gap))
    if failed:
        raise SystemExit(f"{len(failed)}/{len(trials)} failed (phase, gap): {failed}")

    if board:
        target = board / engine.replace(" ", "") / package
        shutil.copytree(folder / package, target, dirs_exist_ok=True)
        shutil.copyfile(ROOT / "tests/complex_check.js", target / "complex_check.js")
        main = target / "main.js"
        source = main.read_text()
        setup = '        tree=require("tree")(data,Storage);\n'
        marker = "            last=now;\n"
        assert source.count(setup) == source.count(marker) == 1
        init = "        var reference=JSON.parse(" + json.dumps(board_oracle.read_text()) + ");\n"
        if suite == "repeat":
            init += "        tree.current_scene.first_swap=reference.phase;tree.current_scene.gap=reference.gap;\n"
        init += '        var report=require("complex_check")(tree.current_scene,reference);\n'
        source = source.replace(setup, setup + init)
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
        "--sweep", nargs=2, type=int, metavar=("MIN_GAP", "MAX_GAP"),
        help="Compare all removal phases for a range of gaps and report every failing pair"
    )
    scenes.add_argument(
        "--replay", nargs=2, type=int, metavar=("PHASE", "GAP"),
        help="Compare one repeated support removal against GodotPhysics3D"
    )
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
    if args.sweep and (args.s31 or not 1 <= args.sweep[0] <= args.sweep[1] <= 18):
        parser.error("--sweep requires 1 <= min_gap <= max_gap <= 18 and runs on the host only")
    if args.replay:
        phase, gap = args.replay
        if phase < 2 or gap < 1 or phase + gap > 20:
            parser.error("Expected phase >= 2, gap >= 1 and phase + gap <= 20")
    suite = next((name for name in ("support", "branch", "coupled") if getattr(args, name)), "complex")
    with tempfile.TemporaryDirectory() as tmp:
        addon = Path(tmp) / "world.node"
        build_native.build(["box2d", "bullet"], addon, host=True)
        if args.replay or args.sweep:
            check(Path(tmp) / "Repeat", addon, "GodotPhysics3D",
                  args.s31 / "repeat" if args.s31 else None, "repeat",
                  replay=tuple(args.replay) if args.replay else None, sweep=args.sweep)
            sys.exit(0)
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
        if args.branch:
            check(Path(tmp) / "Repeat", addon, "GodotPhysics3D",
                  args.s31 / "repeat" if args.s31 else None, "repeat")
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
