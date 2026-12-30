"""Check the native GridMap tree against Bullet's original topology and leaf order."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.aot import spatial
from platforms.godot.dynamics import build_native


class GridTree(unittest.TestCase):
    def test_compound(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "tree"
            subprocess.run(
                [
                    "g++", "-std=c++17", "-O1", "-g", "-pthread", "-no-pie", "-fno-rtti",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    "-I", build_native.HERE, "-I", build_native.dependency("bullet") / "src",
                    Path(__file__).with_suffix(".cpp"), *spatial.host_objects(), "-o", binary,
                ],
                check=True,
            )
            subprocess.run([binary], check=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
