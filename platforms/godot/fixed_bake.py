"""Renderiza diretamente as pecas, materiais, luzes e cameras da cena Godot."""
import base64
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bake

AXIS = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
ORIGIN = (0, 0, 0)


def triangles(piece, mat):
    """Godot usa ordem horaria. As faces do Blender usam a ordem inversa."""
    points = np.frombuffer(base64.b64decode(piece["vertices"], validate=True), "<f4").reshape(-1, 3)
    index = np.frombuffer(base64.b64decode(piece["indices"], validate=True), "<i4")
    if not index.size:
        index = np.arange(len(points))
    if not np.isfinite(points).all() or index.min() < 0 or index.max() >= len(points):
        raise ValueError("Vertice ou indice invalido no cenario")
    xyz = points[:, [0, 2, 1]].copy()
    xyz[:, 1] *= -1
    mesh = bpy.data.meshes.new("Godot")
    mesh.from_pydata(xyz.tolist(), [], index.reshape(-1, 3)[:, ::-1].tolist())
    # Unir as costuras de normais para o chanfro e a espessura funcionarem.
    if piece.get("bevel") or piece.get("thickness"):
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
            bm.to_mesh(mesh)
        finally:
            bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("Godot", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def build_piece(kit, piece):
    transform = AXIS.transposed() @ Matrix(piece["matrix"] + [[0, 0, 0, 1]])
    kind = piece["type"]
    if kind == "panel":
        obj = kit.panel(ORIGIN, (0, 0, -1), *piece["size"], piece["power"], piece["color"])
        obj.matrix_world = transform.normalized()
        return
    transform = transform @ AXIS
    mat = kit.material(**piece["material"])
    if kind == "box":
        # As coordenadas dos azulejos sao relativas ao piso, em metros.
        x, y, z = piece["size"]
        half = Vector((x, z, y)) * .5
        mid = transform.translation
        obj = kit.box(mid-half, mid+half, mat, bevel=0)
    elif kind == "cylinder":
        h = piece["height"] * .5
        obj = kit.rod((0, 0, -h), (0, 0, h), piece["bottom"], mat,
                      sides=piece["segments"], r2=piece["top"])
    elif kind == "sphere":
        obj = kit.ball(ORIGIN, piece["radius"], mat, segments=piece["segments"], rings=piece["rings"]+1)
        transform = transform @ Matrix.Diagonal((1, 1, piece["height"]/(2*piece["radius"]), 1))
    elif kind == "torus":
        hi, lo = piece["outer"], piece["inner"]
        obj = kit.ring(ORIGIN, (hi+lo)/2, (hi-lo)/2, mat, segments=piece["segments"], rings=piece["rings"])
    elif kind == "mesh":
        obj = triangles(piece, mat)
    else:
        raise ValueError("Forma desconhecida: " + kind)
    obj.matrix_world = transform
    if piece.get("thickness"):
        obj.modifiers.new("Espessura", "SOLIDIFY").thickness = piece["thickness"]
    if piece.get("bevel"):
        edge = obj.modifiers.new("Chanfro", "BEVEL")
        edge.width, edge.segments, edge.limit_method = piece["bevel"], 2, "ANGLE"


def scene(data, variant=""):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kit = bake.Kit()
    for piece in data["geometry"]:
        if not piece.get("variant") or piece["variant"] == variant:
            build_piece(kit, piece)
    for light in data["lights"]:
        kit.lamp(light["at"], light["power"] * 4*math.pi**2, light["color"])
    kit.ambient = data["ambient"]
    for view in data["views"]:
        at = [a+b for a,b in zip(view["eye"],view["fwd"])]
        kit.view(view["name"], view["eye"], at, view["zone"], view["focal"])
        kit.views[-1]["camera_axes"] = [view["right"], view["up"], [-x for x in view["fwd"]]]
    bpy.context.view_layer.update()
    return kit


def main():
    package, out, name, samples, *variants = sys.argv[sys.argv.index("--")+1:]
    data = json.loads(Path(package).read_text())["rooms"][name]
    for variant in ["", *variants]:
        kit = scene(data, variant)
        path = Path(out)/(variant or name)
        path.mkdir(parents=True, exist_ok=True)
        bpy.ops.preferences.addon_enable(module="cycles")
        bake.shoot(kit, path, int(samples), resolution=(704,528))
        (path / "room.json").write_text(json.dumps({"views": kit.views}))


if __name__ == "__main__":
    main()
