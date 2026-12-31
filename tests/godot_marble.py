"""Run a pinned Marble3D project through Godot, the S31 exporter and ASan/UBSan."""

import argparse
import hashlib
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics.build_native import app_blocks  # noqa: E402
from platforms.godot.import_compat import import_project  # noqa: E402
from tests.godot_character import build_replay  # noqa: E402

REVISION = "e206c4100e6d1ebe4606ce92cc4d89a5ad8b10f7"
URL = f"https://codeload.github.com/Shuntoon/Marble3D_Project_FIles/zip/{REVISION}"
SHA256 = "af94b683948b38ad1caddcb1feaef4090df8d056ea3654f69c879b03133f9489"
TOUCH = "left,right,forward,backward:jump,use_ability,reset,quit"


def extract(archive, work):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Marble3D archive differs from the pinned revision")
    with zipfile.ZipFile(archive) as src:
        src.extractall(work, [n for n in src.namelist() if "/.godot/" not in n])
    game = work / "game"
    (work / f"Marble3D_Project_FIles-{REVISION}").rename(game)
    return game


def run(work, label, cmd):
    log = work / f"{label}.log"
    with log.open("w") as out:
        result = subprocess.run(cmd, cwd=work, text=True, stdout=out, stderr=subprocess.STDOUT, timeout=120)
    text = log.read_text()
    if result.returncode or "SCRIPT ERROR:" in text or "runtime error:" in text:
        raise RuntimeError(f"{log}\n{text[-1500:]}")
    # The menu reuses scenery without a LevelManager. Level 2 is the last level.
    # Keep these upstream diagnostics in the log and reject unexpected errors.
    for line in text.splitlines():
        if "ERROR:" in line and 'Node not found: "%LevelManager"' not in line and (
                "No level scene in You Win Screen to transition to!" not in line):
            raise RuntimeError(f"{log}: {line}")
    return [list(map(float, line.split()[1:])) for line in text.splitlines() if line.startswith("MARBLE ")]


def compare(reference, native):
    assert len(reference) == len(native) == 2
    for level, (a, b) in enumerate(zip(reference, native), 1):
        assert len(a) == len(b) == 5
        assert a[0] == b[0] == level and a[-1] == b[-1] == level * 2
        for expected, actual, tol in zip(a[1:4], b[1:4], (.015, .06, .08)):
            assert math.isclose(expected, actual, abs_tol=tol), (level, expected, actual)
        print(f"Level {level} (floor, jump, travel) Godot {a[1:4]} APP1 {b[1:4]}")


def check_memory(module):
    # The same image must run with a single BSS on older firmware.
    header = module[:128]
    bss, size, table, count = struct.unpack_from("<4I", header, 56)
    blocks = app_blocks(header)
    assert len(blocks) == 3 and max(blocks) <= 2883584, blocks
    assert sum(blocks) == bss + size + 4096
    assert table + count * 4 == len(module)
    image = module[128:table]
    pointers = {}
    for (raw,) in struct.iter_unpack("<I", module[table:]):
        site = raw & 0x7FFFFFFF
        target, = struct.unpack_from("<I", image, site)
        if blocks[0] <= target < bss + size:
            assert raw >> 31 and site >= 8 and target not in pointers
            pointers[target] = struct.unpack_from("<4sI", image, site - 8)
    assert pointers == {blocks[0]: (b"RAM1", blocks[1] - 4096),
                        blocks[0] + blocks[1] - 4096: (b"RAM1", blocks[2])}, pointers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for logs, sources and exports")
    parser.add_argument("--archive", type=Path, help="Cached upstream ZIP. Defaults to downloading it.")
    parser.add_argument("--all", action="store_true", help="Also export Linux, Windows and Android")
    parser.add_argument("--godot", default="godot")
    args = parser.parse_args()
    work = args.output.resolve()
    work.mkdir(parents=True)
    archive = args.archive or work / "upstream.zip"
    if not args.archive:
        subprocess.run(["curl", "-fLsS", URL, "-o", archive], check=True, timeout=180)
    game = extract(archive, work)
    ref = work / "reference"
    shutil.copytree(game, ref)
    engine = shutil.which(args.godot)
    if not engine:
        raise FileNotFoundError(args.godot)
    cmd = [engine, "--headless", "--path", ref]
    imported = import_project(cmd, os.environ)
    (work / "import.log").write_text(imported.stdout)
    if imported.returncode or "SCRIPT ERROR:" in imported.stdout:
        raise RuntimeError(work / "import.log")
    expected = run(work, "reference", [*cmd, "--fixed-fps", "60", "--script",
                                       ROOT / "tests/godot_marble_reference.gd"])
    env = dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect"), C3D_APP_SD_ASSETS="1",
               C3D_APP_SCALE="4", C3D_APP_COMPACT="1", C3D_APP_TRIANGLES="12000",
               C3D_APP_RASTER_TRIANGLES="12000")
    dest = work / "packages"
    dest.mkdir()
    target = ["--all", dest, "--android-renderer", "mobile"] if args.all else ["--zip", dest / "game.zip"]
    subprocess.run([sys.executable, ROOT / "platforms/godot/export.py", game, "--native-app",
                    "--godot", engine, "--touch", TOUCH, *target], env=env, cwd=ROOT, check=True)
    with zipfile.ZipFile(dest / "game.zip") as package:
        files = set(package.namelist())
        check_memory(package.read("NMarble3D/main.clrn"))
        assert {"NMarble3D/main.clrn", "NMarble3D/assets.bin"} <= files
        assert not any(p.endswith((".js", ".gd")) for p in files)
        assert package.read("NMarble3D/assets.bin") == (work / "inspect/assets.bin").read_bytes()
    replay = build_replay(work, ROOT / "tests/godot_marble.cpp")
    compare(expected, run(work, "native", [replay]))


if __name__ == "__main__":
    main()
