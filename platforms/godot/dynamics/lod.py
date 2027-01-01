"""Fit a physics scene to the raster budget without touching collision shapes."""

import ctypes as ct
import math
from ctypes.util import find_library

import numpy as np


def simplify(surface, target, api, *, error=0.1, terrain=False):
    indices = np.ascontiguousarray(surface["indices"], dtype=np.uint32)
    xyz = np.ascontiguousarray(surface["points"], dtype=np.float32)
    if (
        indices.ndim != 1
        or not indices.size
        or indices.size % 3
        or xyz.ndim != 2
        or indices.max() >= len(xyz)
        or not np.isfinite(xyz).all()
        or xyz.shape[1:] != (3,)
    ):
        raise ValueError("Geometria inválida para redução")
    # Weld only identical positions and texture coordinates. Leave UV seams
    # to meshoptimizer so palette textures do not bleed into other materials.
    attributes = [xyz] + [
        np.asarray(surface[k]).reshape(len(xyz), -1)
        for k in ("uv", "colors", "joints")
        if k in surface
    ]
    _, first, remap = np.unique(
        np.column_stack(attributes), axis=0, return_index=True, return_inverse=True
    )
    indices = np.ascontiguousarray(first[remap.reshape(-1)[indices]], dtype=np.uint32)
    out = np.empty_like(indices)
    # Only large static surfaces are split into sectors later. A relative
    # error of 10% across a 100 m level can move a road above its collider.
    # Preserve the boundaries between materials and target 4 cm in world
    # units. This is a simplifier metric, not a strict displacement bound.
    landscape = terrain and float(np.ptp(xyz[:, :2], axis=0).max()) > 30
    options = 0
    if landscape:
        error = min(error, 0.04 / float(np.ptp(xyz, axis=0).max()))
        options = 1  # meshopt_SimplifyLockBorder
    count = api(out, indices, len(indices), xyz, len(xyz), 12, target * 3, error, options, None)
    if count < 3:
        raise ValueError("Simplificação vazia, reduza a geometria na origem")
    if not landscape and (count > 3 * max(target * 2, 1800) or len(np.unique(out[:count])) > 2048):
        # Non-manifold surfaces can block all edge collapses. Cluster vertices
        # on separate axes, keeping seams apart and discarding degenerate faces.
        extent = np.maximum(np.ptp(xyz, axis=0), 1e-6)
        for resolution in (128, 96, 64, 48, 40, 32, 28, 24, 20, 16):
            cells = np.rint((xyz - xyz.min(axis=0)) * resolution / extent)
            keys = [cells] + [np.floor(a * 32) for a in attributes[1:]]
            _, first, remap = np.unique(
                np.column_stack(keys), axis=0, return_index=True, return_inverse=True
            )
            triangles = first[remap.reshape(-1)[indices]].reshape(-1, 3)
            triangles = triangles[
                (np.diff(np.sort(triangles), axis=1) != 0).all(axis=1)
            ]
            out = triangles.reshape(-1)
            count = len(out)
            if len(first) < 1900 and len(triangles) <= target * 2:
                break
        if not count:
            raise ValueError("A malha desapareceu na redução")
    kept, idx = np.unique(out[:count], return_inverse=True)
    surface["indices"] = idx.reshape(-1).tolist()
    for key in ("points", "uv", "colors", "joints"):
        if key in surface:
            surface[key] = [surface[key][i] for i in kept]


def fit_plain_props(objects, budget):
    """Last pass for plain, small props whose disconnected faces resist edge collapses."""
    candidates = []
    room = budget
    for obj in objects:
        for surface in obj["surfaces"]:
            cost = len(surface["indices"]) // 3
            if (cost < 128 or obj.get("deform") or obj.get("bones")
                    or any(k in surface for k in ("uv", "colors", "joints", "face_colors"))
                    or np.ptp(surface["points"], axis=0).max() > 8):
                room -= cost
            else:
                candidates.append((cost, surface))
    if room < len(candidates) * 32:
        return
    for remaining, (cost, surface) in enumerate(sorted(candidates, key=lambda x: x[0])):
        target = room // (len(candidates) - remaining)
        if cost > target >= 32:
            xyz = np.array(surface["points"])
            extent = np.maximum(np.ptp(xyz, axis=0), 1e-6)
            normalized = (xyz - xyz.min(axis=0)) / extent
            indices = np.asarray(surface["indices"])
            for resolution in (48, 32, 24, 20, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4):
                cells, remap = np.unique(np.rint(normalized * resolution), axis=0, return_inverse=True)
                faces = remap.reshape(-1)[indices].reshape(-1, 3)
                keys = np.sort(faces, axis=1)
                valid = (np.diff(keys, axis=1) != 0).all(axis=1)
                faces = faces[valid][np.unique(keys[valid], axis=0, return_index=True)[1]]
                if 12 <= len(faces) <= target:
                    centers = np.zeros_like(cells)
                    np.add.at(centers, remap.reshape(-1), xyz)
                    centers /= np.bincount(remap.reshape(-1))[:, None]
                    kept, idx = np.unique(faces, return_inverse=True)
                    surface.update(points=centers[kept].tolist(), indices=idx.reshape(-1).tolist())
                    cost = len(faces)
                    break
        room -= cost


def optimizer():
    library = find_library("meshoptimizer")
    if not library:
        raise ValueError("Instale libmeshoptimizer para reduzir esta cena 3D")
    api = ct.CDLL(library).meshopt_simplify
    size = ct.c_size_t
    index = np.ctypeslib.ndpointer(dtype=np.uint32, ndim=1, flags="C_CONTIGUOUS")
    api.argtypes = [
        index,
        index,
        size,
        np.ctypeslib.ndpointer(dtype=np.float32, ndim=2, flags="C_CONTIGUOUS"),
        size,
        size,
        size,
        ct.c_float,
        ct.c_uint,
        ct.c_void_p,
    ]
    api.restype = size
    return api


def fit(scene, budget, *, characters=(), terrain_slots=()):
    objects = scene["objects"]
    lights = scene["lights"]
    if len(lights) > 6 and not scene.get("native_lamps"):
        # Prefer lights near a moving object, preserving authored priority on ties.
        points = [o["at"] for o in objects if o.get("rigid")] or [
            o["at"] for o in objects
        ]

        def distance(light):
            if light["type"] == "directional" or not points:
                return 0.0
            return min(math.dist(p, light["at"]) for p in points)

        scene["lights"] = sorted(lights, key=distance)[:6]
        print(f"C3D: {len(lights)} luzes, mantendo 6 próximas dos corpos")
    surfaces = [s for o in objects for s in o["surfaces"]]
    total = sum(len(s["indices"]) // 3 for s in surfaces)
    if total <= budget and all(
        sum(len(s["points"]) for s in o["surfaces"]) <= 2048 for o in objects
    ):
        return {}
    api = optimizer()
    # Keep simple props, reserve room for topology that cannot be collapsed.
    if not total:
        raise ValueError("Cena sem triângulos para simplificar")
    ratio = min(1.0, budget * 0.82 / total)
    details = {}
    surface_limit = 1800 if scene.get("triangle_budget", 0) > 5000 else 1500
    for slot, o in enumerate(objects):
        fine = []
        for s in o["surfaces"]:
            count = len(s["indices"]) // 3
            target = min(450 if o.get("rigid") else surface_limit, max(64, int(count * ratio)))
            if slot in characters:
                fine.append(s.copy())
            if o.get("deform"):
                continue
            if count > target or len(s["points"]) > 2048:
                # The camera follows CharacterBody3D at close range. A 10%
                # collapse error can erase whole skinned limbs and trim.
                simplify(s, target, api, terrain=slot in terrain_slots)
                if fine:
                    simplify(fine[-1], target, api, error=0.01)
        if fine and sum(len(s["points"]) for s in fine) <= 2048:
            details[slot] = fine
    actual = sum(len(s["indices"]) // 3 for s in surfaces)
    if actual > budget and not terrain_slots and not characters and scene.get("game"):
        fit_plain_props(objects, budget)
        actual = sum(len(s["indices"]) // 3 for s in surfaces)
    print(f"C3D: {total} → {actual} triângulos visuais, colisões preservadas")
    return details


def pack_shapes(scenes, *, min_points=16, separate_meshes=False):
    """Share vertex buffers in scenes.js using the bridge's exact Q16.16 values."""
    streams = {}

    def visit(n):
        for shape in n.get("body3", {}).get("shapes", []):
            if len(shape.get("vertices", [])) < min_points:
                continue
            vertices = shape.pop("vertices")
            key = tuple(math.floor(x * 65536 + 0.5) for p in vertices for x in p)
            if not all(-2147483648 <= x <= 2147483647 for x in key):
                raise ValueError(n["path"] + ": colisão fora de Q16.16")
            # An indexed mesh and a convex hull with the same points have
            # different in-memory representations. Only share like layouts.
            indexed = separate_meshes and shape["kind"] == 6
            shape["stream"] = streams.setdefault((indexed, key), len(streams))
        for c in n["children"]:
            visit(c)

    for root in scenes.values():
        visit(root)
    return [points for _, points in streams]


def bake_palettes(scene):
    """Replace a palette texture only if every triangle stays inside one texel."""
    import base64
    import io

    from PIL import Image

    palettes = {}
    baked = 0
    for obj in scene["objects"]:
        for s in obj["surfaces"]:
            if "texture" not in s or "alpha" in s or "colors" in s or s["color"] != 0xFFFFFF:
                continue
            index = s["texture"]
            if index not in palettes:
                with Image.open(
                    io.BytesIO(base64.b64decode(scene["textures"][index]))
                ) as im:
                    palettes[index] = (
                        np.array(im.convert("RGB"), dtype=np.int32)
                        if max(im.size) <= 16
                        else None
                    )
            palette = palettes[index]
            if palette is None:
                continue
            height, width = palette.shape[:2]
            uv = np.asarray(s["uv"])
            if not np.isfinite(uv).all() or np.any(np.abs(uv) >= 16):
                continue
            texels = np.floor(uv * [width, height]).astype(int)
            triangles = texels[np.asarray(s["indices"], dtype=int).reshape(-1, 3)]
            if np.any(triangles != triangles[:, :1]):
                continue
            x, y = triangles[:, 0].T
            if s["repeat"]:
                x, y = x % width, y % height
            else:
                x, y = x.clip(0, width - 1), y.clip(0, height - 1)
            s["face_colors"] = (palette[y, x] @ [65536, 256, 1]).tolist()
            del s["texture"], s["uv"], s["repeat"]
            baked += len(triangles)
    if baked:
        print(f"C3D: {baked} faces com cor de paleta sem amostragem de textura")
