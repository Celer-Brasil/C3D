"""APP1 clock, input, ABI fallback and S31 log parser. No hardware required."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from s31_addons import ROOT, parse, build


class MeterTest(unittest.TestCase):
    def test_samples(self):
        line = "[CLRN] C3D APP1 frames=90 ms=3000 ticks=90 drops=0 peak=34 slow=0 scale=6 flags=55\n"
        tag = "VaelBench01"
        log = line + "[CLRN] " + tag + "\n" + line * 3 + "[APP1] exit 1\n" + line
        data = parse(log, tag)
        self.assertEqual((data["frames"], data["hz"], data["fps"]), (270, 30, 30))
        self.assertEqual(parse(log.replace(line, "", 2), tag, 180)["frames"], 180)
        for wrong in (
            line,
            log + log,
            log.replace("frames=90", "frames=89"),
            log.replace(line, "", 2),
            log.replace(tag, tag + "0"),
            log.split("[APP1] exit")[0],
            log.replace("exit 1", "exit 2"),
        ):
            with self.assertRaises(ValueError):
                parse(wrong, tag)

    @unittest.skipUnless(build.sdk_path(), "CelerOS SDK")
    def test_controller(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            app = folder / "VaelBenchClock"
            app.mkdir()
            piece = dict(
                path="Clock/Face",
                at=[0, 0, 0],
                surfaces=[
                    dict(
                        points=[[0, -1, -1], [0, 0, 1], [0, 1, -1]],
                        indices=[0, 1, 2],
                        double=True,
                        glow=True,
                        color=0x808080,
                    )
                ],
            )
            camera = dict(
                valid=True,
                path="Camera",
                current=True,
                eye=[-5, 0, 0],
                forward=[1, 0, 0],
                fov=90,
                vertical=True,
            )
            scene = dict(
                name=app.name, app1=True, objects=[piece], cameras=[camera], lights=[], bus=dict(pad=True)
            )
            source = build.package(scene, app)
            self.assertFalse(list(app.glob("*.js")))
            (folder / "behaviors.inc").write_text("#define APP_INPUT\n#define C3D_RETAIN_SIX\n" + source)
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-I",
                    folder,
                    "-I",
                    build.sdk_path() / "tools/native/common",
                    ROOT / "tests/addon_pacing.cpp",
                    "-o",
                    folder / "test",
                ],
                check=True,
            )
            subprocess.run([folder / "test"], check=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
