"""Partition large static MeshInstance3D surfaces for the APP1 distance selector."""
import math
from types import SimpleNamespace

from .. import world
from . import rig


def partition(obj, bit):
    # Keep every triangle whole. Index attributes by the original vertex ID,
    # including duplicated positions on UV seams. Use the same power-of-two
    # quantization for shared points on both sides of a sector boundary.
    for s in obj["surfaces"]:
        points = s["points"]
        large = any(max(axis) - min(axis) > 30 for axis in zip(*points))
        groups = {}
        for at in range(0, len(s["indices"]), 3):
            face = s["indices"][at:at + 3]
            if len(face) != 3 or any(i < 0 or i >= len(points) for i in face):
                raise ValueError(obj["path"] + ": índices inválidos")
            key = ()
            if large:
                key = tuple(math.floor(sum(axis) / 60) for axis in zip(*(points[i] for i in face)))
            groups.setdefault(key, []).append((at // 3, face))
        chunks = []
        scale = 1
        for faces in groups.values():
            for start in range(0, len(faces), 680):
                rows = faces[start:start + 680]
                indices = [i for _, face in rows for i in face]
                ids = dict.fromkeys(indices)
                remap = {idx: k for k, idx in enumerate(ids)}
                part = dict(s, indices=[remap[i] for i in indices])
                for field in ("points", "colors", "uv"):
                    if field in s:
                        part[field] = [s[field][i] for i in ids]
                if "face_colors" in s:
                    part["face_colors"] = [s["face_colors"][i] for i, _ in rows]
                extent = max(max(axis) - min(axis) for axis in zip(*part["points"]))
                while extent > 31.99 * scale:
                    scale *= 2
                chunks.append(part)
        for part in chunks:
            pts = part["points"]
            pivot = [round((min(a) + max(a)) * 1024 / scale) * scale / 2048 for a in zip(*pts)]
            center = [a + b for a, b in zip(obj["at"], pivot)]
            radius = max(math.dist(p, pivot) for p in pts) + .001 * scale
            part["points"] = [[(x - y) / scale for x, y in zip(p, pivot)] for p in pts]
            yield dict(path=obj["path"], at=center, center=center, surfaces=[part],
                       radius=radius, scale=scale, bit=bit)


def prepare(data, budget):
    objects = data["renderer"]["objects"]
    if not any(any(abs(x) >= 16 for s in o["surfaces"] for p in s["points"] for x in p)
               for o in objects if not o.get("rigid")):
        return []
    nodes = [n for root in data["scenes"].values() for n in rig.walk(root)]
    fixed = set(rig.slots(data)) | set(data.get("copy_slots", []))
    for n in nodes:
        fixed.update(n.get("body3", {}).get("meshes", []))
        fixed.update(n.get("wheel_meshes", []))
    owners = {n["mesh_slot"]: n for n in nodes if "mesh_slot" in n}
    static = [i for i, o in enumerate(objects) if i not in fixed and
              owners.get(i, {}).get("type") == "MeshInstance3D" and
              not owners[i].get("mesh_motion") and "mesh_pivot" not in owners[i] and
              set(o) <= {"path", "at", "surfaces", "gloss"}]
    if not static:
        return []
    kept = [i for i in range(len(objects)) if i not in static]
    mapping = {i: k for k, i in enumerate(kept + static)}
    regions = []
    for i in static:
        bit = 1 << mapping[i]
        owners[i]["grid_mask"] = bit
        del owners[i]["mesh_slot"]
        regions.extend(partition(objects[i], bit))
    for n in nodes:
        if "mesh_slot" in n:
            n["mesh_slot"] = mapping[n["mesh_slot"]]
        if "wheel_meshes" in n:
            n["wheel_meshes"] = [mapping[v] for v in n["wheel_meshes"]]
        if "rig" in n:
            n["rig"]["slot"] = mapping[n["rig"]["slot"]]
        if "body3" in n:
            n["body3"]["meshes"] = [mapping[v] for v in n["body3"]["meshes"]]
    if "copy_slots" in data:
        data["copy_slots"] = [mapping[i] for i in data["copy_slots"]]
    objects[:] = [objects[i] for i in kept]
    if len(regions) > 1024:
        raise ValueError("APP1: mais de 1024 setores de terreno")
    entries = [(r, SimpleNamespace(faces=range(len(r["surfaces"][0]["indices"]) // 3))) for r in regions]
    fixed_cost = sum(len(s["indices"]) // 3 for o in objects for s in o["surfaces"])
    for reach in range(32, 0, -1):
        for r in regions:
            r["end"] = r["radius"] + reach
        slots, _, left, right = world.peak(entries)
        if slots + len(objects) <= 64 and 2 * max(left, right) + fixed_cost <= budget:
            print(f"APP1: {len(static)} malhas estáticas, {len(regions)} setores, alcance mínimo {reach} m")
            return regions
    raise ValueError(f"APP1: terreno excede o limite ({slots + len(objects)}/64, {2*max(left,right)+fixed_cost}/{budget})")


def defines(regions):
    bits = ",".join(str(r["bit"]) + "u" for r in regions)
    scales = ",".join(str(r["scale"]) for r in regions)
    return (f"#define C3D_TERRAIN 1\nconstexpr unsigned terrainBits[]={{{bits}}};\n"
            f"constexpr float terrainScales[]={{{scales}}};\n")
