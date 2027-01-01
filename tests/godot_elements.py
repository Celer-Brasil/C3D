"""Compare the C3D day cycle against live Elements3D lights and weather."""

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

from godot_addons import ROOT, prepare, build


def capture(work):
    project = work / "game"
    prepare(project)
    for args in [
        ["--import"],
        ["-s", ROOT / "tests/addons_scene.gd"],
        ["-s", ROOT / "tests/elements_scene.gd", "--", work],
    ]:
        result = subprocess.run(
            ["godot", "--headless", "--path", project, *args],
            text=True,
            timeout=90,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if result.returncode or "ERROR:" in result.stdout:
            raise AssertionError(result.stdout)


def validate(work, mode, export):
    scene = json.loads((work / (mode + ".json")).read_text())
    if export:
        trace = work / "trace.json"
        trace.write_text(json.dumps([None] * (360 if mode == "Snow" else 1442)))
        os.environ.update(
            C3D_TOUCH_TRACE=str(trace),
            C3D_BENCH="retained",
            C3D_VERIFY_RETAINED="all",
            C3D_PROFILE="1",
        )
        dest = ROOT / "build/elements"
        dest.mkdir(parents=True, exist_ok=True)
        build.build(copy.deepcopy(scene), True)
        shutil.copyfile(ROOT / "build/godot/Clima.png", dest / (mode + "Replay.png"))
        if mode == "Auto":
            build.build(scene, False, path=dest / "Clima.zip")
        return
    app = work / "Clima"
    app.mkdir(exist_ok=True)
    src = build.package(scene, app)
    assert ("skyDay[]" in src) == (mode != "Snow")
    assert not list(app.glob("*.js"))
    (work / "behaviors.inc").write_text(src)
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O2",
            "-I",
            work,
            ROOT / "tests/elements.cpp",
            "-o",
            work / "check",
        ],
        check=True,
    )
    subprocess.run(
        [work / "check", app / "models.bin", work / (mode + ".bin"), mode],
        check=True,
        cwd=work,
        timeout=30,
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        capture(folder)
        export = sys.argv[1:] == ["--export"]
        for name in ("Thunderstorm", "Snow", "Auto"):
            validate(folder, name, False)
            if export:
                validate(folder, name, True)
        if export:
            # Keep reference views at the original screen size for review.
            for ppm in folder.glob("*.ppm"):
                with Image.open(ppm) as frame:
                    frame.save(ROOT / "build/elements" / (ppm.stem + ".png"))
