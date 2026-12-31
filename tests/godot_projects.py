"""Integração opcional. Baixa os dois projetos auditados em revisões fixas."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.noderun import node  # noqa: E402  (o Node 24 de alguns hosts cai ou trava)

PROJECTS = {
    "snake": ("MCMLXXXV/godot-snake-game", "756094763f49f2d74a24114a14d841a1b6aa287f"),
    "mines": ("Awfyboy/Minesweeper", "8ec5dff0abe22b09c7af14cc0c737143e3493233"),
}


def verify(name, source):
    repo, revision = PROJECTS[name]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if source:
            project = source.resolve() / name
        else:
            project = work / name
            subprocess.run(["git", "init", "-q", project], check=True)
            subprocess.run(
                ["git", "fetch", "-q", "--depth=1", f"https://github.com/{repo}.git", revision],
                cwd=project,
                check=True,
            )
            subprocess.run(["git", "checkout", "-q", "--detach", revision], cwd=project, check=True)
        if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project, text=True).strip() != revision:
            raise ValueError(f"Confira a revisão de {name}")
        for stage in ("before", "after"):
            if subprocess.check_output(["git", "status", "--porcelain"], cwd=project):
                raise ValueError(f"{name}: alterações no projeto ({stage})")
            if stage == "before":
                bundle = work / "app.zip"
                subprocess.run(
                    [sys.executable, ROOT / "platforms/godot/export.py", project, "--zip", bundle],
                    check=True,
                )
        with zipfile.ZipFile(bundle) as z:
            names = {Path(entry).name for entry in z.namelist()}
            if names != {
                "app.json",
                "license.json",
                "scenes.js",
                "main.js",
                "tree.js",
                "draw.js",
                "atlas.png",
            }:
                raise ValueError("Conteúdo inesperado no pacote")
            for entry in z.namelist():
                (work / Path(entry).name).write_bytes(z.read(entry))
        for check in ("godot_projects.js", "godot_ui.js"):
            node([str(Path(__file__).with_name(check).resolve()), name, str(work)], timeout=30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="Pasta com os checkouts snake e mines")
    args = parser.parse_args()
    for game in PROJECTS:
        verify(game, args.local)
