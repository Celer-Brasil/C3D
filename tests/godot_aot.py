"""Replay Godot projects and inherited themes in the same C++ translation units used by APP1."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AOT = ROOT / "platforms/godot/aot"
SDK = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
DRIVER = Path(__file__).with_suffix(".cpp")
GAMES = {"mines": "mines", "snake": "snake", "pong": "physics/2d/pong"}


def verify(name, project, tmp):
    out = tmp / "cpp"
    bundle = tmp / "app.zip"
    touch = (
        ["--touch", "left_move_up,left_move_down:right_move_up,right_move_down"]
        if name == "pong"
        else []
    )
    subprocess.run(
        [
            sys.executable,
            AOT.parent / "export.py",
            project,
            "--native-app",
            "--zip",
            bundle,
            *touch,
        ],
        check=True,
        env=dict(os.environ, C3D_AOT_SEED="59", C3D_AOT_INSPECT=str(out)),
    )
    with zipfile.ZipFile(bundle) as z:
        files = {Path(key).name: z.read(key) for key in z.namelist()}
        expected = {"main.clrn", "app.json"}
        if name in GAMES:
            expected.add("license.json")
        assert len(z.namelist()) == len(expected) and set(files) == expected
        manifest = json.loads(files["app.json"])
        assert manifest["main"] == "main.clrn" and "native" in manifest["requires"]
        image = files["main.clrn"]
        assert image[:4] == b"CLRN" and image[112:116] == b"APP1"
    symbols = json.loads((out / "symbols.json").read_text())
    names = {"FIELD": symbols["fields"], "METHOD": symbols["methods"]}
    identifiers = set(re.findall(r"(FIELD|METHOD)_(\w+)", DRIVER.read_text()))
    host = out / "host_test.cpp"
    host.write_text(
        '#include "app.cpp"\n#include "host.cpp"\n'
        + "".join(
            f"#define {kind}_{key} {names[kind][key]}\n"
            for kind, key in sorted(identifiers)
            if key in names[kind]
        )
        + DRIVER.read_text()
    )
    binary = tmp / "replay"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-g",
            "-fwrapv",
            "-no-pie",
            "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all",
            "-DC3D_TEST",
            "-D" + name.upper(),
            "-I",
            AOT,
            "-I",
            SDK / "tools/native/common",
            host,
            "-o",
            binary,
        ],
        check=True,
    )
    if name in ("mood", "grid", "boxes", "buttons", "names", "flow", "paused_areas", "finger", "action_edges"):

        def trace(command):
            run = subprocess.run(
                command, cwd=tmp, check=True, text=True, capture_output=True, timeout=30
            )
            assert "ERROR:" not in run.stderr and "runtime error:" not in run.stderr, (
                run.stderr
            )
            (line,) = [s for s in run.stdout.splitlines() if s.startswith("TRACE ")]
            return json.loads(line[6:])

        local = tmp / "godot"
        shutil.copytree(project, local, ignore=shutil.ignore_patterns(".godot"))
        for rate in (["30", "120"] if name == "action_edges" else [None]):
            command = [os.environ.get("GODOT", "godot"), "--headless", "--path", local]
            if rate:
                command += ["--fixed-fps", rate, "--quit-after", "25"]
            reference = trace(command + ["--script", "res://oracle.gd"])
            result = trace([binary, rate] if rate else [binary])
            assert result == reference and all(
                isinstance(a, bool) == isinstance(b, bool)
                for a, b in zip(result, reference)
            ), (result, reference)
            print(name, "Godot == APP1", len(reference), result)
    else:
        subprocess.run([binary], cwd=tmp, check=True, timeout=30)
    print(
        f"APP1 OK {name} {len(image)} bytes sha256={hashlib.sha256(image).hexdigest()}",
        flush=True,
    )


def rotated_label(tmp):
    project = tmp / "rotated"
    shutil.copytree(ROOT / "tests/fixtures/theme", project, ignore=shutil.ignore_patterns(".godot"))
    scene = project / "main.tscn"
    scene.write_text(scene.read_text().replace(
        'text = "Ilha do Farol"',
        'pivot_offset = Vector2(4, -3)\npivot_offset_ratio = Vector2(0.5, 0.5)\n'
        'text = "Ilha do Farol"'
    ).replace("outline_size = 1", "outline_size = 4"))
    script = project / "main.gd"
    script.write_text(script.read_text() + '\nfunc _ready() -> void:\n\tvar title: Label = $Title\n\ttitle.rotation = 0.25\n')
    verify("rotated", project, tmp)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, default=ROOT / "build/compat")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        rotated_label(Path(tmp))
    for name in ("theme", "grid", "boxes", "buttons", "paused_areas", "finger", "action_edges", "names", "flow", "texture_rect", "alpha", "nine_patch", "gauge"):
        with tempfile.TemporaryDirectory() as tmp:
            verify(name, ROOT / "tests/fixtures" / name, Path(tmp))
    # Repeat the same reflow/scroll oracle with independent Godot tracking
    # for spaces and letters. Keep the unstyled project as a regression.
    with tempfile.TemporaryDirectory() as tmp:
        reader = Path(tmp) / "tracked"
        shutil.copytree(ROOT / "tests/fixtures/flow", reader, ignore=shutil.ignore_patterns(".godot"))
        scene = reader / "main.tscn"
        scene.write_text(
            scene.read_text()
            .replace('[node name="Reader"', '[sub_resource type="FontVariation" id="Tracked"]\n'
                     'spacing_glyph = 2\nspacing_space = 5\n\n[node name="Reader"')
            .replace("layout_mode = 2", 'theme_override_fonts/font = SubResource("Tracked")\nlayout_mode = 2')
        )
        verify("flow", reader, Path(tmp))
    for game, folder in GAMES.items():
        with tempfile.TemporaryDirectory() as tmp:
            verify(game, args.local.resolve() / folder, Path(tmp))
