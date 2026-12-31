"""Bake static reflection probes from the exported, world-space triangles."""

import base64
import io

import numpy as np
from PIL import Image

SKY = 64
SIDE = 16


def _rgb(value):
    return np.array([(int(value) >> bit) & 255 for bit in (16, 8, 0)], dtype=np.float32)


def _pack(rgb):
    r, g, b = np.clip(rgb, 0, 255).astype(np.uint16).reshape(-1, 3).T
    return ((r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)).astype("<u2").tobytes()


def _record(seq):
    return "{" + ",".join(map(str, seq)) + "}"


def _vector(seq):
    return _record(f"{float(x):.9e}f" for x in seq)


def directions(side):
    """Godot cubemap order. Image rows run down, including the two poles."""
    v, u = np.mgrid[:side, :side].astype(np.float32) * (2 / side) + 1 / side - 1
    c = np.ones_like(u)
    return np.stack([(c, -v, -u), (-c, -v, u), (u, c, v), (u, -c, -v),
                     (u, -v, c), (-u, -v, -c)], axis=-1).transpose(3, 1, 2, 0)


def capture_objects(scene, nodes, copies):
    # Grouping keeps only the first instance in the mesh table. Recover each
    # static placement, excluding wheels and animated copies in local space.
    hidden = {i for node in nodes for i in node.get("wheel_meshes", [])}
    for i, obj in enumerate(scene["objects"]):
        if i in hidden or obj.get("sway"):
            continue
        if i not in copies:
            yield obj
            continue
        for node in nodes:
            if node.get("mesh_slot") == i and not node.get("mesh_motion"):
                x, y, z = node["position"]
                yield dict(obj, at=[-z, -x, y])
    yield from scene.get("regions", [])


def _triangles(scene, objects):
    """Keep texture coordinates so each ray samples the hit surface's atlas."""
    points, colors, flags, coords, layers, textures = [], [], [], [], [], []
    repeat = []
    for obj in objects:
        if obj.get("rigid") or obj.get("metal") or obj.get("bones"):
            continue
        for s in obj["surfaces"]:
            ids = np.asarray(s["indices"], dtype=np.int32).reshape(-1, 3)
            if not len(ids):
                continue
            verts = np.asarray(s["points"], dtype=np.float32) * obj.get("scale", 1) + obj["at"]
            # The native model uses (-Z,-X,Y). Probe volumes use Godot axes.
            points.append((verts[:, [1, 2, 0]] * [-1, 1, -1])[ids])
            colors.extend(s.get("face_colors") or [s["color"]] * len(ids))
            repeat.extend([s.get("repeat", False)] * len(ids))
            flags.extend([s.get("glow", False)] * len(ids))
            layers.extend([obj.get("layers", 1)] * len(ids))
            if "texture" in s and "uv" in s:
                coords.append(np.asarray(s["uv"], dtype=np.float32)[ids])
                textures.extend([s["texture"]] * len(ids))
            else:
                coords.append(np.zeros((len(ids), 3, 2), dtype=np.float32))
                textures.extend([-1] * len(ids))
    if not points:
        return None
    tri = np.concatenate(points).astype(np.float32)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(1e-12, np.linalg.norm(n, axis=1, keepdims=True))
    ambient = _rgb((scene.get("environment") or {}).get("ambient", 0x808080)) / 255
    light = np.broadcast_to(ambient**2, n.shape).copy()
    for lamp in scene.get("lights", []):
        if lamp["type"] != "directional":
            continue
        x, y, z = lamp["direction"]
        facing = np.maximum(0, n @ [y, -z, x])
        light += facing[:, None] * lamp["power"] * (_rgb(lamp["color"]) / 255)**2
    light[flags] = 1
    tint = np.asarray(colors, dtype=np.uint32)[:, None] >> [16, 8, 0] & 255
    images = {}
    for index in set(textures) - {-1}:
        with Image.open(io.BytesIO(base64.b64decode(scene["textures"][index]))) as im:
            images[index] = np.asarray(im.convert("RGB"), dtype=np.float32) / 255
    return tri, tint * np.sqrt(light), np.asarray(layers), np.concatenate(coords), np.asarray(textures), np.asarray(repeat), images


def _capture(probe, geometry, background):
    """Trace a small fixed set of rays, rejecting triangles outside each cube face."""
    axes = np.asarray(probe["axes"], dtype=np.float32)
    origin = probe["at"] + np.asarray(probe["offset"]) @ axes
    rgb = np.zeros_like(background) if probe["interior"] else background.copy()
    if geometry is None:
        return rgb
    tri, colors, layers, coords, textures, repeat, images = geometry
    local = ((tri - origin) @ axes.T).astype(np.float32)
    a, b, c = local.transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    u, v = np.cross(c - a, a), np.cross(a, b - a)
    plane = np.sum(a*n, axis=1)
    reach = probe["distance"] or 2 * max(probe["half"])
    valid = (layers & probe["mask"]) != 0
    for face, rays in enumerate(directions(SIDE)):
        k = face // 2
        z = local[:, :, k] * (1 if face % 2 == 0 else -1)
        mask = valid & (z.max(axis=1) > 0)
        for other in ((k+1) % 3, (k+2) % 3):
            x = local[:, :, other]
            mask &= (x <= z).any(axis=1) & (x >= -z).any(axis=1)
        ids = np.flatnonzero(mask)
        if not len(ids):
            continue
        direction = rays.reshape(-1, 3)
        direction = (direction / np.linalg.norm(direction, axis=1, keepdims=True)).T.copy()
        # Limit peak workspace even when an entire city fits in one face.
        depth = np.full(SIDE*SIDE, reach, dtype=np.float32)
        for start in range(0, len(ids), 512):
            part = ids[start:start+512]
            denom = n[part] @ direction
            with np.errstate(divide="ignore", invalid="ignore"):
                t = plane[part, None] / denom
                s = (u[part] @ direction) / denom
                r = (v[part] @ direction) / denom
                hit = (t > .01) & (t < depth) & (s >= 0) & (r >= 0) & (s+r <= 1)
            if not hit.any():
                continue
            t[~hit] = np.inf
            cols = np.flatnonzero(hit.any(axis=0))
            i = t.argmin(axis=0)[cols]
            depth[cols] = t[i, cols]
            pick = part[i]
            pixel = colors[pick].copy()
            for texture in np.unique(textures[pick]):
                if texture < 0:
                    continue
                active = textures[pick] == texture
                image = images[texture]
                st = coords[pick[active]]
                uv = (st[:, 0] + s[i, cols][active, None]*(st[:, 1]-st[:, 0])
                      + r[i, cols][active, None]*(st[:, 2]-st[:, 0]))
                wh = np.array(image.shape[1::-1])
                uv = np.where(repeat[pick[active], None], uv % 1, np.clip(uv, 0, 1))
                ix, iy = np.minimum((uv * wh).astype(int), wh-1).T
                pixel[active] *= image[iy, ix]
            rgb[face].reshape(-1, 3)[cols] = pixel
    return rgb


def bake(scene, probes, static_objects):
    env = (scene.get("environment") or {})
    cube = env.get("cubemap")
    metals = [o.get("metal") for o in scene["objects"]]
    if not cube and not (probes and any(metals)):
        return "", b""
    data = bytearray()
    prefix = "#define C3D_CUBEMAP 1\n"
    if cube:
        sky = np.stack([np.frombuffer(base64.b64decode(face), np.uint8).reshape(SKY, SKY, 3)
                        for face in cube["faces"]]).astype(np.float32)
        sky = np.clip(sky * np.sqrt(cube["gain"]), 0, 255)
        rotation = np.asarray(cube["rotation"]) * cube["flips"]
        prefix += f"#define C3D_CUBE_SKY {SKY}\n#define C3D_CUBE_TRANSFORM {_record(map(_vector, rotation))}\n"
        data.extend(_pack(sky))
    if any(metals):
        boxes = []
        geometry = _triangles(scene, static_objects) if probes else None
        for probe in probes:
            if cube and not probe["interior"]:
                rays = directions(SIDE) @ np.asarray(probe["axes"]) @ rotation
                d = np.abs(rays).argmax(axis=-1)
                x, y, z = rays.transpose(3, 0, 1, 2)
                u = np.where(d == 0, np.where(x >= 0, -z, z), np.where((d == 2) & (z < 0), -x, x))
                v = np.where(d == 1, np.where(y >= 0, z, -z), -y)
                scale = np.max(np.abs(rays), axis=-1)
                face = 2*d + (np.take_along_axis(rays, d[..., None], -1)[..., 0] < 0)
                uv = np.clip((np.array([u, v])/scale + 1)*(SKY/2), 0, SKY-1).astype(int)
                bg = sky[face, uv[1], uv[0]]
            else:
                bg = np.broadcast_to(_rgb(env.get("background", 0)), (6, SIDE, SIDE, 3)).copy()
            capture = _capture(probe, geometry, bg)
            boxes.append(_record([_vector(probe["at"]), _vector(probe["half"]), _vector(probe["offset"]),
                                  _record(map(_vector, probe["axes"])), len(data)//2, int(probe["box"]),
                                  f'{float(probe["intensity"])}f', f'{float(probe["blend"])}f',
                                  f'{int(probe["receivers"])}u']))
            data.extend(_pack(capture))
        coats = [_record([f"{float(m[0])}f", f"{float(m[1])}f", f"{int(m[2])}u", f"{int(m[3])}u",
                          f'{int(obj.get("layers",1))}u']) if m else "{}"
                 for m, obj in zip(metals, scene["objects"])]
        prefix += f"#define C3D_METALS {_record(coats)}\n"
        if boxes:
            prefix += f"#define C3D_PROBE_SIDE {SIDE}\n#define C3D_PROBES {_record(boxes)}\n"
            print(f"APP1: {len(boxes)} ReflectionProbe estáticas, seis faces {SIDE} × {SIDE} por volume")
    return prefix, bytes(data)
