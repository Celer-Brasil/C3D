"""FloraTree3D -> parâmetros de crescimento. A geometria só existe em RAM."""
import math
from pathlib import Path
import shutil
import struct

from modelkit import Mesh, linear

# Ordem de flora::Branching em branching.h e de TreeRecipe em core/flora.inc.
BRANCH = ("start end density break_chance phyllotaxis_angle angle crown_angle_variation "
          "flatness randomness up_attraction length length_variation crown_influence "
          "apical_dominance angle_curve").split()
SHAPES = ["Other", "Conical", "Spherical", "Hemispherical", "InverseConical",
          "TaperedCylindrical", "Spreading", "Flame"]
AXES = ((0, -1, 0), (0, 0, 1), (-1, 0, 0))
RECIPE = struct.Struct("<32fI8B")


def model(data, path):
    if data.get("kind") != "flora.v1":
        raise ValueError(path + ": receita procedural desconhecida")
    f = data["fields"]
    age = data["age"]
    progress = 1 if age < 0 else min(1, age / max(.001, data["mature"]))
    values = [f["trunk.height"], *(f["branches." + k] for k in BRANCH),
              f["trunk.radius"], f["trunk.flare"], f["trunk.taper"], f["trunk.randomness"],
              f["branches.gravity_strength"] * (1 - f["branches.stiffness"]),
              f["foliage.leaf_size"], progress]
    axes = [v for axis in data.get("axes", AXES) for v in axis]
    if len(axes) != 9 or not all(math.isfinite(v) and abs(v) <= 10000 for v in values + axes):
        raise ValueError(path + ": parâmetros de flora inválidos")
    tree = Mesh([("root", None, (0, 0, 0))])
    # Posições locais têm 1/2048 m. Árvores altas usam a escala do objeto.
    reach = max(values[0] * (1.5 + f["branches.length"]), values[16] * values[17] * 2)
    tree.scale = max(1, math.ceil(max(map(abs, axes)) * reach / 15))
    if tree.scale > 32:
        raise ValueError(path + ": escala de flora excessiva")
    far = bool(data.get("far"))
    tree.vertex_budget, tree.face_budget = (64, 96) if far else (128, 192)
    shape = SHAPES.index(data["shape"]) if data["shape"] in SHAPES else 0
    flags = int(data["leaves"]) | (int(data["under"]) << 1) | (far << 2)
    tree.recipe = RECIPE.pack(*values, *(x/tree.scale for x in axes), int(data["seed"]) & 0xffffffff,
                              *linear(int(data["wood"])), *linear(int(data["leaf"])), shape, flags)
    tree.header = Path(data["header"])
    return tree


def finish(path, models, index, directory):
    """Após write_pack, completar as entradas vazias e reservar a cauda em PSRAM."""
    trees = [(index[k], m) for k, m in models.items() if hasattr(m, "recipe")]
    if not trees:
        return 0
    trees.sort(key=lambda pair: pair[0]["id"])
    headers = {m.header.resolve() for _, m in trees}
    if len(headers) != 1 or not trees[0][1].header.is_file():
        raise ValueError("Reinstale godot-flora com branching.h")
    shutil.copyfile(trees[0][1].header, directory / "flora_branching.h")
    raw = bytearray(path.read_bytes())
    start = len(raw)
    end = start + RECIPE.size * len(trees)
    tail = end
    for entry, tree in trees:
        # Sem clipes. clipAt referencia a receita e raio negativo indica geração pendente.
        struct.pack_into("<5If", raw, 8 + 44*entry["id"] + 20, len(raw), len(raw), len(raw), 0, 0, -1)
        raw.extend(tree.recipe)
        tail += 12 * tree.vertex_budget + 10 * tree.face_budget
        entry["tris"] = tree.face_budget
    path.write_bytes(raw)
    (directory / "flora_config.h").write_text(
        '#include "flora_branching.h"\n'
        f'#define C3D_FLORA_START {start}u\n#define C3D_FLORA_END {end}u\n'
        f'#define C3D_FLORA_RAM {tail-end}u\n')
    print(f"Flora: {len(trees)} receitas, {end-start} bytes, {tail-end} bytes de geometria em RAM")
    return tail - end
