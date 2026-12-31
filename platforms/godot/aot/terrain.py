"""Partition large static MeshInstance3D surfaces for the APP1 distance selector."""
import math
from types import SimpleNamespace

from .. import world
from . import rig


def repeat_uv(surface):
    """Wrap by whole periods per triangle, bisect edges spanning over 30 repeats."""
    if not surface.get("repeat") or all(-16 <= x < 15.999 for p in surface["uv"] for x in p):
        return surface
    fields = [k for k in ("points", "uv", "colors") if k in surface]
    output = dict(surface, indices=[], **{k: [] for k in fields})
    if "face_colors" in surface:
        output["face_colors"] = []
    seen = {}
    for start in range(0, len(surface["indices"]), 3):
        stack = [[tuple(tuple(surface[k][i]) for k in fields) for i in surface["indices"][start:start+3]]]
        while stack:
            tri = stack.pop()
            spans = [max(abs(x - y) for x, y in zip(tri[i][1], tri[i-1][1])) for i in range(3)]
            if max(spans) > 30:
                i = spans.index(max(spans))
                a, b, c = tri[i-1], tri[i], tri[(i+1) % 3]
                mid = tuple(tuple((x+y)/2 for x, y in zip(v, w)) for v, w in zip(a, b))
                stack.extend(([a, mid, c], [mid, b, c]))
                if len(stack) > 64 or len(output["indices"]) > 60000:
                    raise ValueError("APP1: repetição UV excessiva")
                continue
            origin = [round((min(axis) + max(axis)) / 2) for axis in zip(*(v[1] for v in tri))]
            for point, uv, *other in tri:
                key = (point, tuple(x-y for x, y in zip(uv, origin)), *other)
                if key not in seen:
                    seen[key] = len(seen)
                    for field, value in zip(fields, key):
                        output[field].append(value)
                output["indices"].append(seen[key])
            if "face_colors" in surface:
                output["face_colors"].append(surface["face_colors"][start // 3])
    return output


def spatial_batches(rows, points):
    """Keep nearby triangles in the same draw slot, independent of import order."""
    # Even with no shared vertices this leaves room under the 2048-vertex cap.
    capacity = 680
    if len(rows) <= capacity:
        yield rows
        return

    def centroid(row, axis):
        a, b, c = row[1]
        return points[a][axis] + points[b][axis] + points[c][axis]

    def width(axis):
        coords = [centroid(row, axis) for row in rows]
        return max(coords) - min(coords)

    axis = max((0, 1), key=width)
    rows.sort(key=lambda row: centroid(row, axis))
    # Divide the required slots rather than halving the face count. An
    # odd number of slots would otherwise turn into two half-full meshes.
    slots = math.ceil(len(rows) / capacity)
    mid = round(len(rows) * (slots // 2) / slots)
    yield from spatial_batches(rows[:mid], points)
    yield from spatial_batches(rows[mid:], points)


def partition(obj, bit, cell_size=20):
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
            # Match Mesh.add before grouping. A degenerate triangle on a
            # cell boundary can otherwise create an entirely empty sector.
            a, b, c = (points[i] for i in face)
            u = [x - y for x, y in zip(b, a)]
            v = [x - y for x, y in zip(c, a)]
            if math.hypot(*(u[i-1]*v[i] - u[i]*v[i-1] for i in range(3))) < 1e-10:
                continue
            key = ()
            if large and cell_size:
                key = tuple(math.floor(sum(axis) / (3 * cell_size)) for axis in zip(*(points[i] for i in face)))
            groups.setdefault(key, []).append((at // 3, face))
        chunks = []
        scale = 1
        for faces in groups.values():
            for rows in spatial_batches(faces, points):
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
                if not math.isfinite(extent):
                    raise ValueError(obj["path"] + ": dimensão inválida")
                while extent > 31.99 * scale:
                    scale *= 2
                chunks.append(part)
        for part in chunks:
            part = repeat_uv(part)
            pts = part["points"]
            pivot = [round((min(a) + max(a)) * 1024 / scale) * scale / 2048 for a in zip(*pts)]
            center = [a + b for a, b in zip(obj["at"], pivot)]
            radius = max(math.dist(p, pivot) for p in pts) + .001 * scale
            part["points"] = [[(x - y) / scale for x, y in zip(p, pivot)] for p in pts]
            yield dict(path=obj["path"], at=center, center=center, surfaces=[part],
                       radius=radius, scale=scale, bit=bit, layers=obj.get("layers", 1))


def static_slots(data):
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
              set(o) <= {"path", "at", "surfaces", "gloss", "layers"}]
    return static


def prepare(data, budget):
    static = static_slots(data)
    if not static:
        return []
    objects = data["renderer"]["objects"]
    nodes = [n for root in data["scenes"].values() for n in rig.walk(root)]
    owners = {n["mesh_slot"]: n for n in nodes if "mesh_slot" in n}
    kept = [i for i in range(len(objects)) if i not in static]
    if len(kept) > 32:
        raise ValueError(f"APP1: {len(kept)}/32 malhas permanentes mais {len(static)} estáticas")
    mapping = {i: k for k, i in enumerate(kept + static)}
    fixed_cost = sum(len(s["indices"]) // 3 for i in kept for s in objects[i]["surfaces"])
    # A coarse partition can preserve more distant scenery under the 64-slot
    # cap. Retry finer cells when the bounding spheres overlap too much.
    extended = budget > world.TRIANGLES
    best = 0
    for cell_size in ((0, 40, 20) if extended else (20,)):
        regions = [r for i in static for r in partition(objects[i], 1 << mapping[i], cell_size)]
        if len(regions) > 1024:
            raise ValueError("APP1: mais de 1024 setores de terreno")
        entries = [(r, SimpleNamespace(faces=range(len(r["surfaces"][0]["indices"]) // 3)))
                   for r in regions]
        # The maximum simultaneous cost cannot decrease as reach grows.
        lo, hi = 1, 128 if extended else 32
        while lo <= hi:
            reach = (lo + hi) // 2
            for r in regions:
                r["end"] = r["radius"] + reach
            slots, _, left, right = world.peak(entries)
            cost = 2 * max(left, right) + fixed_cost
            if slots + len(kept) <= 64 and cost <= budget:
                best = reach
                lo = reach + 1
            else:
                hi = reach - 1
        if best:
            break
    if not best:
        raise ValueError(f"APP1: terreno excede o limite ({slots + len(kept)}/64, {cost}/{budget})")
    for r in regions:
        r["end"] = r["radius"] + best
    from .spatial import remap_slots
    remap_slots(nodes, mapping)
    for i in static:
        if mapping[i] < 32:
            owners[i]["grid_mask"] = 1 << mapping[i]
        else:
            owners[i]["terrain_high"] = 1 << (mapping[i] - 32)
        del owners[i]["mesh_slot"]
    if "copy_slots" in data:
        data["copy_slots"] = [mapping[i] for i in data["copy_slots"]]
    objects[:] = [objects[i] for i in kept]
    print(f"APP1: {len(kept)} permanentes, {len(static)} malhas estáticas, {len(regions)} setores, alcance mínimo {best} m")
    return regions


def defines(regions):
    if any(r["bit"] > 0xffffffffffffffff for r in regions):
        indices = [r["bit"].bit_length() - 1 for r in regions]
        return (
            f"#define C3D_TERRAIN 1\n#define C3D_TERRAIN_WORDS {max(indices)//32 + 1}\n"
            "constexpr unsigned short terrainIndices[]={" + ",".join(map(str, indices)) + "};\n"
            "constexpr float terrainScales[]={" + ",".join(str(r["scale"]) for r in regions) + "};\n"
        )
    wide = any(r["bit"] > 0xffffffff for r in regions)
    bits = ",".join(str(r["bit"]) + ("ull" if wide else "u") for r in regions)
    scales = ",".join(str(r["scale"]) for r in regions)
    prefix = "#define C3D_WIDE_TERRAIN 1\n" if wide else ""
    kind = "unsigned long long" if wide else "unsigned"
    return (prefix + f"#define C3D_TERRAIN 1\nconstexpr {kind} terrainBits[]={{{bits}}};\n"
            f"constexpr float terrainScales[]={{{scales}}};\n")
