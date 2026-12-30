"""Compilação opcional do backend de física 2D para CLRN da Guition S31."""

from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BODIES = {"CharacterBody2D", "StaticBody2D", "Area2D", "TileMapLayer"}


def check_scene(data):
    cfg = data.get("physics2d", {})
    if not cfg.get("fixed_shapes") or len(data["scenes"]) != 1 or data.get("globals"):
        raise ValueError("A física nativa requer uma cena com formas fixas e sem autoload.")
    if not 1 <= cfg["ticks"] <= 1000:
        raise ValueError("Frequência de física fora do intervalo de 1 a 1000 Hz.")
    root = data["scenes"][data["main"]]
    if root["type"] not in ("Node2D", "Node") or any(root.get("position", [])) or root.get("rotation"):
        raise ValueError("Use uma raiz Node ou Node2D sem transformação para a física nativa.")
    bodies = shapes = 0

    def check_values(node, values):
        if any(not -32768 <= value < 32768 for value in values):
            name = node.get("path") or node["type"]
            raise ValueError(f"{name}: valor da física fora do intervalo Q16.16.")

    def visit(n, depth):
        nonlocal bodies, shapes
        kind = n["type"]
        if kind in BODIES:
            if depth != 1 or (kind == "TileMapLayer" and n.get("rotation")):
                raise ValueError("Corpos devem ser filhos diretos da raiz e mapas não podem girar.")
            if not n.get("position"):
                raise ValueError("Corpo sem posição inicial.")
            check_values(n, [*n["position"], n.get("floor_snap_length", 0), n.get("safe_margin", 0)])
            for x, y, w, h, *_ in n.get("tile_boxes", []):
                check_values(n, [x + w / 2, y + h / 2, w / 2, h / 2])
            bodies += 1
            shapes += len(n.get("tile_boxes", []))
            if n.get("max_slides", 0) > 8:
                raise ValueError("O backend CLRN aceita até oito deslizamentos por passo.")
        if kind == "CollisionShape2D" and not n["disabled"]:
            check_values(n, [*n["position"], *n.get("box", []), n.get("radius", 0)])
            shapes += 1
        if kind == "AnimationPlayer":
            if depth == 1:
                raise ValueError("A física nativa não admite animação da raiz.")
            if depth == 2:
                for clip in n["clips"].values():
                    for track in clip["tracks"]:
                        if track[2] == "position":
                            for key in track[1]:
                                check_values(n, key[1])
        for child in n["children"]:
            visit(child, depth + 1)

    visit(root, 0)
    if bodies > 30 or shapes > 256:
        raise ValueError("O backend CLRN aceita até 30 corpos ou áreas e 256 formas.")


def compile_core(app, sdk):
    folder = sdk.resolve() / "tools/native"
    builder = folder / "build_core.py"
    if not builder.is_file():
        raise ValueError("Defina CELEROS_ROOT para compilar a física nativa.")
    output = subprocess.check_output(
        [
            sys.executable,
            builder,
            "--target",
            "esp32s31",
            "--compact",
            "core_world",
            "--src",
            HERE / "physics2d.cpp",
            "--src",
            folder / "runtime.c",
            "--out",
            app / "world.bin",
        ],
        text=True,
    )
    if re.findall(r"\[\d+\]\s+(core_\w+)", output) != ["core_world"]:
        raise ValueError("Entradas do módulo CLRN incompatíveis.")
    print(output, end="")
