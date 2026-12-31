"""Export SpaceLab to APP1 and compare two render rates with the Godot reference."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build_replay(work, driver):
    from platforms.godot.aot import spatial

    out = work / "inspect"
    symbols = json.loads((out / "symbols.json").read_text())
    driver = driver.read_text()
    host = out / "replay.cpp"
    host.write_text(
        '#include "app.cpp"\n#include "host.cpp"\n'
        + "".join(
            f"#define {prefix}_{key} {symbols[table][key]}\n"
            for prefix, table in (("FIELD", "fields"), ("METHOD", "methods"))
            for key in sorted(set(re.findall(rf"\b{prefix}_(\w+)", driver)))
        )
        + driver
    )
    binary = work / "native"
    sdk = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS"))
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-pthread",
            "-g",
            "-O1",
            "-fwrapv",
            "-no-pie",
            "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all",
            "-DC3D_TEST",
            "-I",
            out,
            "-I",
            spatial.HERE,
            "-I",
            sdk / "tools/native/common",
            host,
            spatial.HERE / "raster.cpp",
            *spatial.host_objects(),
            "-o",
            binary,
        ],
        check=True,
    )
    return binary


def test_character(work):
    project = work / "project"
    shutil.copytree(
        ROOT / "tests/fixtures/rigid3d",
        project,
        ignore=shutil.ignore_patterns(".godot"),
    )
    if os.environ.get("C3D_APP_LIGHTS", "1") != "0":
        # Exercise the GDNC property path as well as the direct C++ writes
        # in the bowling test. This fixture is shared with other exporters.
        scene = project / "world.tscn"
        scene.write_text(scene.read_text().replace(
            '[node name="Sun" type="DirectionalLight3D" parent="."]',
            '[node name="Sun" type="DirectionalLight3D" parent="."]\nvisible = false',
        ))
        with (project / "world.gd").open("a") as script:
            script.write(
                "\nfunc _ready() -> void:\n"
                "\t$Sun.visible = not $Sun.visible\n"
                "\t$Sun.light_energy = 0.75\n"
                "\t$Sun.shadow_enabled = true\n"
            )
    result = subprocess.run(
        [
            os.getenv("GODOT", "godot"),
            "--headless",
            "--fixed-fps",
            "180",
            "--path",
            project,
            "--script",
            ROOT / "tests/physics_reference.gd",
        ],
        timeout=30,
        check=True,
        text=True,
        capture_output=True,
    )
    assert "ERROR:" not in result.stderr, result.stderr
    (ref,) = [
        json.loads(line.split(" ", 1)[1])
        for line in result.stdout.splitlines()
        if line.startswith("C3D_REFERENCE ")
    ]
    subprocess.run(
        [
            sys.executable,
            ROOT / "platforms/godot/export.py",
            project,
            "--native-app",
            "--zip",
            work / "app.zip",
        ],
        check=True,
        env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")),
    )
    if os.environ.get("C3D_APP_LIGHTS", "1") != "0":
        assert "#define C3D_CONTACTS " in (work / "inspect/model.inc").read_text()
    binary = build_replay(work, Path(__file__).with_suffix(".cpp"))
    for fps in [ref["ticks"], 30]:
        lines = subprocess.check_output(
            [binary, str(fps)], text=True, timeout=60
        ).splitlines()
        assert len(lines) == len(ref["samples"]) == 6
        for line, sample in zip(lines, ref["samples"]):
            hits, y, player, floor, ray = line.split()
            assert int(hits) == sample["hits"], (line, sample)
            assert abs(float(y) - sample["y"]) < 0.08, (line, sample)
            assert abs(float(player) - sample["player_y"]) < 0.01, (line, sample)
            assert int(floor) == sample["floor"], (line, sample)
            assert int(ray) == bool(sample["ray"]), (line, sample)
        print("APP1 SpaceLab OK", fps, "FPS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_character(Path(tmp))
