"""Testes opcionais com dois projetos 2D oficiais em uma revisão fixa do Godot."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent.parent))
from platforms.godot.noderun import node  # noqa: E402  (o Node 24 de alguns hosts cai ou trava)
EXPORT = HERE.parents[1] / "platforms/godot/export.py"
PROJECTS = {
    "pong": "left_move_up,left_move_down:right_move_up,right_move_down",
    "kinematic_character": "move_left,move_right:jump",
}


def prepare(root, local):
    manifest = json.loads(HERE.with_suffix(".json").read_text())
    base = f"https://raw.githubusercontent.com/godotengine/godot-demo-projects/{manifest['revision']}"

    def download(item):
        path, expected = item
        if local:
            data = (local / path).read_bytes()
        else:
            data = subprocess.check_output(
                ["curl", "-fsSL", "--retry", "2", "--max-time", "60", f"{base}/{path}"]
            )
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if actual != expected:
            raise ValueError("Conteúdo diferente da revisão de teste em " + path)
        output = root / path
        output.parent.mkdir(exist_ok=True, parents=True)
        output.write_bytes(data)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, manifest["blobs"].items()))


def check(root, name, actions, native=False):
    project = root / "2d" / name
    shutil.copy2(root / "LICENSE.md", project)
    archive = root / (name + ".zip")
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    backend = "native" if native else "script"
    subprocess.run(
        [sys.executable, EXPORT, project, "--zip", archive, "--touch", actions, "--physics-2d", backend],
        check=True,
    )
    if before != {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}:
        raise RuntimeError("Exportação alterou o projeto original")
    output = root / name
    output.mkdir()
    with zipfile.ZipFile(archive) as files:
        for info in files.infolist():
            if info.file_size > 128 * 1024:
                raise ValueError(f"Arquivo grande demais: {info.filename}")
            (output / Path(info.filename).name).write_bytes(files.read(info))
    if json.loads((output / "app.json").read_text())["permissions"]:
        raise RuntimeError("Os controles virtuais dispensam permissão de periféricos")
    trace = ""
    if name == "kinematic_character":
        cmd = ["godot", "--headless", "--path", project]
        subprocess.run([*cmd, "--import"], check=True, stdout=subprocess.DEVNULL, timeout=60)
        result = subprocess.check_output(
            [*cmd, "--fixed-fps", "120", "-s", HERE.with_suffix(".gd")], text=True, timeout=30
        )
        trace = next(
            line.removeprefix("C3D_ORACLE ") for line in result.splitlines() if line.startswith("C3D_ORACLE ")
        )
    test = [HERE.with_suffix(".js"), name, output, trace]
    node([str(a) for a in test], timeout=30)
    if native:
        if not (output / "world.bin").read_bytes().startswith(b"CLRN"):
            raise RuntimeError("Módulo nativo ausente")
        bridge = root / "physics.node"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O3",
                "-fPIC",
                "-shared",
                "-I",
                os.getenv("NODE_INCLUDE", "/usr/include/node"),
                EXPORT.parent / "physics2d.cpp",
                HERE.with_name("godot_physics_bridge.cpp"),
                "-o",
                bridge,
            ],
            check=True,
        )
        subprocess.run([*test, bridge], check=True, timeout=30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="Pasta com LICENSE.md, 2d/pong e 2d/kinematic_character")
    parser.add_argument(
        "--native",
        action="store_true",
        help="Compilar CLRN e comparar a mesma fonte C++ com o Godot via N-API",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="c3d-physics-") as tmp:
        root = Path(tmp)
        prepare(root, args.local)
        for game, controls in PROJECTS.items():
            check(root, game, controls, args.native and game == "kinematic_character")
