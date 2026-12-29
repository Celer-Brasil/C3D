"""Rasteriza as malhas da camera fixa com Z, UV em perspectiva e cobertura 2x2."""
import base64
import struct

import numpy as np


def render(scene, width=1024, height=600):
    lo = np.maximum([0, 0], np.ceil(scene["area"][:2]).astype(int))
    hi = np.minimum([width, height], np.floor(scene["area"][2:]).astype(int))
    if (lo >= hi).any():
        raise ValueError("Panorama fora da tela")
    invz = np.zeros((height*2, width*2))
    rgb = np.zeros((*invz.shape, 3), dtype=np.float32)
    for piece in scene["pieces"]:
        vertices = np.asarray(piece["vertices"], dtype=np.float64)
        indices = np.asarray(piece["indices"]).reshape((-1, 3))
        glow = set(piece.get("glow", []))
        if "texture" in piece:
            w, h, text = piece["texture"]
            texture = np.frombuffer(base64.b64decode(text), np.uint8).reshape((h, w, 3))
        for i, face in enumerate(indices):
            v = vertices[face]
            a, b, c = v[:, :2]*2
            x, y = np.maximum(2*lo, np.floor(np.minimum(np.minimum(a, b), c)).astype(int))
            u, t = np.minimum(2*hi, np.ceil(np.maximum(np.maximum(a, b), c)).astype(int))
            if x >= u or y >= t:
                continue
            ab, ac = b-a, c-a
            det = ab[0]*ac[1]-ab[1]*ac[0]
            if abs(det) < 1e-6:
                continue
            dx, dy = np.arange(x, u)+.5-a[0], np.arange(y, t)[:, None]+.5-a[1]
            p = (ac[1]*dx-ac[0]*dy)/det
            q = (ab[0]*dy-ab[1]*dx)/det
            rows, cols = np.nonzero((p >= 0) & (q >= 0) & (p+q <= 1))
            if not len(rows):
                continue
            s, k = p[rows, cols], q[rows, cols]
            weights = np.column_stack((1-s-k, s, k))/v[:, 2]
            d = weights.sum(axis=1)
            rows += y
            cols += x
            mask = d > invz[rows, cols]
            if not mask.any():
                continue
            rows, cols = rows[mask], cols[mask]
            invz[rows, cols] = d[mask]
            attr = (weights[mask]/d[mask, None]) @ v[:, 3:]
            color = attr[:, 3:6]
            if "texture" in piece and v[0, 10] >= -.5:
                tx = np.floor(attr[:, 6]*w).astype(int) % w
                ty = np.clip((attr[:, 7]*h).astype(int), 0, h-1)
                color = texture[ty, tx]/255.
            diffuse = np.maximum(0, (attr[:, :3] @ scene["sun"]))[:, None]
            shade = np.asarray(scene["fill"])*.68 + diffuse*scene["light"]*.75
            lit = color*np.sqrt(shade)
            if i in glow:
                lit += [.36, .21, .055]
            rgb[rows, cols] = np.minimum(1, lit)
    samples = (invz > 0).reshape(height, 2, width, 2).sum(axis=(1, 3))
    colors = rgb.reshape(height, 2, width, 2, 3).sum(axis=(1, 3))/np.maximum(1, samples[..., None])
    return np.rint(colors*255).astype(np.uint8), samples >= 2


def spans(scene):
    rgb, mask = render(scene)
    r, g, b = rgb.astype(np.uint16).transpose(2, 0, 1)
    pixels = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
    if not mask.any():
        raise ValueError("Panorama: enquadre o modelo na camera")
    # RGB565 na ordem do painel. Um trecho por sequencia opaca de cada linha.
    result = bytearray()
    for y, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(row, prepend=False, append=False))
        for x, end in edges.reshape((-1, 2)):
            result.extend(struct.pack("<3H", x, y, end-x))
            result.extend(pixels[y, x:end].astype(">u2").tobytes())
    return result
