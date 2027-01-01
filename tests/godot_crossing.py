"""Export and replay the playable VaelGo outdoor encounter."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from godot_vael import ROOT, build, extract, gameplay


def route():
    return (
        [None] * 10
        + [[230, 551], None, [116, 265], None, [116, 265], None]
        + [None] * 21
        + [[150, 405], None, {"buttons": 2}, None]
        + [{"dpad": 8}] * 17
        + [[772, 551], None]
        + [None] * 14
        + [{"buttons": 1}, None, {"buttons": 4}, None]
        + [{"dpad": 1}] * 15
        + ([None] * 14 + [[772, 551], None]) * 4
        + [{"dpad": 2}] * 25
        + [{"dpad": 4}] * 17
        + [None] * 40
    )


def main(export):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        scene = extract(work, outside=True, crossing=True)
        trace = work / "route.json"
        trace.write_text(json.dumps(route()))
        os.environ["C3D_TOUCH_TRACE"] = str(trace)
        if not export:
            app = work / "Travessia"
            app.mkdir()
            objects = scene["objects"]
            hero = gameplay.slot_of(objects, scene["gameplay"]["hero"]["path"])
            field = next(i for i, obj in enumerate(objects) if obj.get("addon") == "grass")
            (work / "behaviors.inc").write_text(build.package(scene, app))
            assert scene["stats"]["models_bytes"] < 90000
            assert scene["stats"]["triangles"] < 4000
            inputs = work / "inputs.txt"
            assert not list(app.glob("*.js"))
            inputs.write_text("".join(build.addon_app.replay(route())))
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-I",
                    work,
                    "-I", build.sdk_path() / "tools/native/common",
                    f"-DHERO={hero}",
                    f"-DMARKS=marks{field}",
                    f"-DBAG=n{len(objects)}v0",
                    ROOT / "tests/vael_crossing.cpp",
                    "-o",
                    work / "test",
                ],
                check=True,
            )
            with inputs.open() as stream:
                subprocess.run([work / "test"], stdin=stream, check=True, timeout=45)
        else:
            os.environ.update(C3D_PROFILE="1", C3D_BENCH="retained", C3D_VERIFY_RETAINED="all")
            for label, length in (("Conversa", 36), ("Combate", 55), ("", len(route()))):
                preview = copy.deepcopy(scene)
                preview["name"] += label
                trace.write_text(json.dumps(route()[:length]))
                build.build(preview, True)
            out = ROOT / "build/vael"
            out.mkdir(parents=True, exist_ok=True)
            build.build(scene, False, path=out / "Travessia.zip")


if __name__ == "__main__":
    main(sys.argv[1:] == ["--export"])
