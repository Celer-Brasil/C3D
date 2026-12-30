"""Pack static GridMap cells into native mesh batches and compound shapes."""

import math
from types import SimpleNamespace

from .. import build, world


def merge_boxes(shapes, seams=False):
    """Join only exactly touching axis-aligned boxes with equal cross sections."""
    boxes = []
    other = []
    for s in shapes:
        if s["kind"] != 1 or any(s["r"]):
            other.append(s)
            continue
        boxes.append(tuple((p - h, p + h, 1) for p, h in zip(s["p"], s["half"])))
    for axis in (0, 2, 1):
        groups = {}
        for box in boxes:
            cross = box[:axis] + box[axis + 1 :]
            groups.setdefault(cross, []).append(box[axis])
        boxes = []
        for cross, ranges in groups.items():
            joined = []
            for lo, hi, count in sorted(ranges):
                if joined and joined[-1][1] == lo:
                    start, end, n = joined[-1]
                    # A regular subdivision reconstructs internal ray hits.
                    # Keep unequal spans separate instead of approximating.
                    if not seams or (n < 1024 and (end - start) == n * (hi - lo)):
                        joined[-1] = (start, hi, n + count)
                        continue
                joined.append((lo, hi, count))
            boxes.extend(cross[:axis] + (span,) + cross[axis:] for span in joined)
    result = [
        dict(
            kind=1,
            r=[0, 0, 0],
            p=[(a + b) / 2 for a, b, _ in box],
            half=[(b - a) / 2 for a, b, _ in box],
        )
        for box in boxes
    ]
    if seams:
        for item, box in zip(result, boxes):
            # Ten bits per axis. A box has no vertex stream so its offset
            # can hold the subdivision counts without growing the record.
            item["cuts"] = sum((r[2] - 1) << (10 * axis) for axis, r in enumerate(box))
    return other + result


def box_faces(piece):
    """Collapse a thin bevel only when all six complete box faces survive."""
    if len(piece["surfaces"]) != 1:
        return
    surface = piece["surfaces"][0]
    verts = surface["points"]
    if not verts:
        return
    bounds = [(min(a), max(a)) for a in zip(*verts)]
    if any(lo >= hi for lo, hi in bounds):
        return
    corners = []
    for p in verts:
        c = tuple(min(span, key=lambda x: abs(x - v)) for v, span in zip(p, bounds))
        if any(abs(a - b) > (hi - lo) * 0.08 for a, b, (lo, hi) in zip(p, c, bounds)):
            return
        corners.append(c)
    indices = surface["indices"]
    groups = {}
    for i in range(0, len(indices), 3):
        tri = indices[i : i + 3]
        points = {corners[j] for j in tri}
        if len(points) != 3:
            continue
        fixed = [(k, a[0]) for k, a in enumerate(zip(*points)) if len(set(a)) == 1]
        if len(fixed) != 1:
            return
        groups.setdefault(fixed[0], []).extend(tri)
    if len(groups) != 6:
        return
    result = []
    for (axis, side), ids in groups.items():
        if len(ids) != 6 or len({corners[j] for j in ids}) != 4:
            return
        # Two triangles sharing an edge instead of a diagonal leave a hole.
        shared = {corners[j] for j in ids[:3]} & {corners[j] for j in ids[3:]}
        a, b = shared
        if sum(x != y for x, y in zip(a, b)) != 2:
            return
        key = tuple(
            (a + origin, b + origin) if k != axis else (side + origin, side + origin)
            for k, ((a, b), origin) in enumerate(zip(bounds, piece["at"]))
        )
        result.append((key, side == bounds[axis][1], ids))
    return corners, result


def simplify(cells):
    """Cull opposite interior quads, retaining per-face UV seams and colors."""
    occupied = {}
    for cell in cells:
        data = box_faces(cell)
        if not data:
            continue
        points, faces = data
        cell["faces"] = []
        cell["corners"] = points
        for key, sign, ids in faces:
            quad = [ids]
            cell["faces"].append(quad)
            opposite = occupied.get((key, not sign))
            if opposite:
                opposite.clear()
                quad.clear()
            else:
                occupied[key, sign] = quad
    for cell in cells:
        if "faces" not in cell:
            continue
        ids = [i for q in cell.pop("faces") if q for i in q[0]]
        if not ids:
            cell["surfaces"] = []
            continue
        table = {k: i for i, k in enumerate(sorted(set(ids)))}
        s = cell["surfaces"][0]
        s["indices"] = [table[k] for k in ids]
        s["points"] = cell.pop("corners")
        for field in ("points", "uv", "colors"):
            if field in s:
                s[field] = [s[field][k] for k in table]


def regions(cells, objects, budget, details=None):
    """Partition a static grid without cutting any cell at a sector edge.

    Use enclosing spheres for the individual batches. A camera within the
    chosen radius of any point on a face must always see its batch. Budget
    for every eye position, including where multiple sectors meet.
    """
    buckets = {}
    for cell in cells:
        key = tuple(math.floor(x / 6) for x in cell["at"][:2])
        buckets.setdefault(key, []).append(cell)
    entries = []
    for group in buckets.values():
        for batch in build.static_batches(group):
            points = [p for s in batch["surfaces"] for p in s["points"]]
            center = [(min(a) + max(a)) / 2 for a in zip(*points)]
            radius = max(math.dist(p, center) for p in points)
            batch["center"] = [a + b for a, b in zip(batch["at"], center)]
            faces = sum(len(s["indices"]) // 3 for s in batch["surfaces"])
            entries.append((batch, SimpleNamespace(faces=range(faces)), radius))
    def cost(surfaces):
        return sum(len(s["indices"]) // 3 for s in surfaces)

    def peak(reach):
        for batch, _, radius in entries:
            batch["end"] = radius + reach
        return world.peak([(b, m) for b, m, _ in entries])

    fixed = sum(cost(obj["surfaces"]) for obj in objects)
    if details:
        # Keep the original reduction if the closer LOD would make the
        # minimum terrain radius impossible on either raster worker.
        _, _, left, right = peak(4)
        for slot, surfaces in details.items():
            extra = cost(surfaces) - cost(objects[slot]["surfaces"])
            if extra > 0 and fixed + extra + 2 * max(left, right) <= budget:
                objects[slot]["surfaces"] = surfaces
                fixed += extra
                print(f'APP1 GridMap: +{extra} triângulos em {objects[slot]["path"]}')
    for reach in range(32, 3, -1):
        slots, _, left, right = peak(reach)
        if slots + len(objects) <= 64 and 2 * max(left, right) + fixed <= budget:
            print(
                f"APP1 GridMap: {len(cells)} células, {len(entries)} setores, alcance mínimo {reach} m"
            )
            return [b for b, _, _ in entries]
    raise ValueError(
        f"APP1: setores do GridMap excedem o orçamento mesmo a 4 m "
        f"({slots + len(objects)}/64 malhas, {fixed} triângulos permanentes "
        f"+ {2 * max(left, right)} de terreno, limite {budget})"
    )


def pack(node, objects, budget, large_grids=None, preserve_faces=False, seams=False):
    if "grid" in node:
        cells = node.pop("grid")
        if "body3" in node:
            body = node["body3"]
            count = len(body["shapes"])
            # A ray starting inside a cell can hit the neighbouring cell.
            # Joining their boxes would remove that boundary and its hit.
            if not preserve_faces:
                body["shapes"] = merge_boxes(body["shapes"], seams)
            print(f"APP1 GridMap: {count} formas → {len(body['shapes'])}")
        if (
            sum(len(s["indices"]) for o in objects + cells for s in o["surfaces"])
            > 3 * budget
        ):
            simplify(cells)
        if (
            large_grids is not None
            and cells
            and sum(len(s["indices"]) for o in objects + cells for s in o["surfaces"])
            > 3 * budget
        ):
            large_grids.append((node, cells))
        else:
            start = len(objects)
            objects.extend(build.static_batches(cells))
            node["grid_mask"] = ((1 << len(objects)) - 1) ^ ((1 << start) - 1)
    for child in node.get("children", []):
        pack(child, objects, budget, large_grids, preserve_faces, seams)
