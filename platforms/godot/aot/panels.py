"""Add light samples to isolated, flat quads without changing the physics mesh."""

from collections import Counter
import math
import numpy as np


def _quads(surface):
    if surface["glow"] or any(
        k in surface for k in ("texture", "colors", "face_colors", "joints")
    ):
        return
    faces = np.asarray(surface["indices"], dtype=int).reshape(-1, 3)
    points = np.asarray(surface["points"], dtype=float)
    uses = Counter(faces.flat)
    # BoxMesh and QuadMesh emit consecutive triangles with separate vertices
    # on each plane. Never split a shared edge of a connected, smooth mesh.
    for i in range(0, len(faces) - 1, 2):
        a, b = faces[i : i + 2]
        corners = set(a) | set(b)
        if len(corners) != 4 or sum(uses[k] for k in corners) != 6:
            continue
        if len(set(a)) != 3 or len(set(b)) != 3:
            continue
        origin = next(k for k in a if k not in b)
        o, u, v = np.roll(a, -list(a).index(origin))
        far = next(k for k in b if k not in a)
        if tuple(np.roll(b, -list(b).index(far))) != (far, v, u):
            continue
        p = points[o]
        x, y = points[u] - p, points[v] - p
        if np.linalg.norm(points[far] - p - x - y) > 1e-5:
            continue
        if min(np.linalg.norm(x), np.linalg.norm(y)) < 0.5 or abs(x @ y) > 1e-4:
            continue
        yield i, (o, u, v, far), p, x, y


def _subdivide(surface, face, corners, p, x, y, w, h):
    ids = {
        (0, 0): corners[0],
        (w, 0): corners[1],
        (0, h): corners[2],
        (w, h): corners[3],
    }
    for j in range(h + 1):
        for i in range(w + 1):
            if (i, j) not in ids:
                ids[i, j] = len(surface["points"])
                surface["points"].append((p + x * (i / w) + y * (j / h)).tolist())
    indices = []
    for j in range(h):
        for i in range(w):
            a, b = ids[i + 1, j], ids[i, j + 1]
            indices.extend(map(int, (ids[i, j], a, b, ids[i + 1, j + 1], b, a)))
    surface["indices"][face * 3 : face * 3 + 6] = indices


def refine(objects, lights, limit):
    """Prioritize panels with long edges relative to the light range."""
    sources = [
        lamp
        for lamp in lights
        if lamp.get("range", 0) > 0 and lamp["type"] != "directional"
    ]
    if not sources:
        return 0
    remaining = min(
        384, limit - sum(len(s["indices"]) // 3 for o in objects for s in o["surfaces"])
    )
    candidates = []
    for index, obj in enumerate(objects):
        if any(
            k in obj
            for k in ("rigid", "deform", "clip", "bones", "particles", "script")
        ):
            continue
        for k, surface in enumerate(obj["surfaces"]):
            for face, corners, p, x, y in _quads(surface):
                dx, dy = np.linalg.norm(x), np.linalg.norm(y)
                normal = np.cross(x, y) / (dx * dy)
                spacing = math.inf
                for lamp in sources:
                    delta = np.asarray(lamp["at"]) - obj["at"] - p
                    if delta @ normal <= 0:
                        continue
                    # Closest point on the rectangle, in the mesh's basis.
                    offset = (
                        delta
                        - x * np.clip((delta @ x) / (dx * dx), 0, 1)
                        - y * np.clip((delta @ y) / (dy * dy), 0, 1)
                    )
                    if np.linalg.norm(offset) < lamp["range"]:
                        spacing = min(spacing, lamp["range"] / 5)
                if max(dx, dy) < spacing * 2:
                    continue
                candidates.append(
                    (max(dx, dy) / spacing, index, k, face, corners, p, x, y, spacing)
                )
    jobs = []
    for _, index, k, face, corners, p, x, y, spacing in sorted(
        candidates, reverse=True
    ):
        obj = objects[index]
        room = 2048 - sum(len(s["points"]) for s in obj["surfaces"])
        # Reserve space for the other jobs on this same object.
        room -= sum(
            (w + 1) * (h + 1) - 4 for i, _, _, _, _, _, _, w, h in jobs if i == index
        )
        w, h = [
            min(11, max(1, math.ceil(np.linalg.norm(axis) / spacing)))
            for axis in (x, y)
        ]
        if (w + 1) * (h + 1) - 4 > room or 2 * (w * h - 1) > remaining:
            continue
        jobs.append((index, k, face, corners, p, x, y, w, h))
        remaining -= 2 * (w * h - 1)
    # Replace later triangles first to keep earlier offsets valid.
    for index, k, face, *args in sorted(jobs, reverse=True):
        _subdivide(objects[index]["surfaces"][k], face, *args)
    return sum(2 * (w * h - 1) for *_, w, h in jobs)
