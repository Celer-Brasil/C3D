"""Malhas articuladas para o Celer 3D: partes rigidas por osso, cor por face.

Metros, Z para cima, frente em +X e esquerda em +Y. Angulos em graus.
"""
import math, struct
import numpy as np

GLOW, DOUBLE = 1, 2


def linear(c):
    """0xRRGGBB como aparece na tela para a cor linear do pacote (gama 2)."""
    return tuple(round(((c >> s & 255) / 255) ** 2 * 255) for s in (16, 8, 0))


class Mesh:
    def __init__(self, bones):
        self.names = [b[0] for b in bones]
        self.bones = [(self.names.index(b[1]) if b[1] else -1, *b[2]) for b in bones]
        self.verts, self.faces, self.clips = [], [], []
        self.cuts = [(0, 0)]

    def add(self, bone, points, faces, flat=False):
        """faces = [(a, b, c[, d]), cor, flags]. Anti-horario visto de fora."""
        self._add(bone, points, faces, flat)
        self.cuts.append((len(self.verts), len(self.faces)))

    def _add(self, bone, points, faces, flat):
        bone = self.names.index(bone)
        pts = np.array(points, float)
        if flat:
            for f in faces:
                loop, color, flags = f[0], f[1], f[2] if len(f) > 2 else 0
                n = np.cross(pts[loop[1]] - pts[loop[0]], pts[loop[2]] - pts[loop[0]])
                n /= np.linalg.norm(n) or 1
                base = len(self.verts)
                self.verts += [(pts[i], n, bone) for i in loop]
                for k in range(2, len(loop)):
                    self.faces.append((base, base + k - 1, base + k, linear(color), flags))
            return
        normal = np.zeros_like(pts)
        tris = []
        for f in faces:
            loop, color, flags = f[0], f[1], f[2] if len(f) > 2 else 0
            for k in range(2, len(loop)):
                t = (loop[0], loop[k - 1], loop[k])
                n = np.cross(pts[t[1]] - pts[t[0]], pts[t[2]] - pts[t[0]])
                if np.linalg.norm(n) < 1e-10:
                    continue
                for i in t:
                    normal[i] += n
                tris.append((*t, linear(color), flags))
        base = len(self.verts)
        for p, n in zip(pts, normal):
            self.verts.append((p, n / (np.linalg.norm(n) or 1), bone))
        self.faces += [(a + base, b + base, c + base, col, fl) for a, b, c, col, fl in tris]

    def loft(self, bone, rings, colors, sides=8, spin=0.5, axis="z", cap=(True, True), flags=0):
        """rings = [(altura, cx, cy, rx, ry)]. colors: uma cor por gomo entre
        aneis, ou funcao (anel, lado) que devolve a cor."""
        pts = []
        for h, cx, cy, rx, ry in rings:
            for i in range(sides):
                a = 2 * math.pi * (i + spin) / sides
                pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a), h))
        paint = colors if callable(colors) else lambda r, s: colors[min(r, len(colors) - 1)]
        faces = []
        up = rings[-1][0] > rings[0][0]
        for r in range(len(rings) - 1):
            for i in range(sides):
                j = (i + 1) % sides
                a, b, c, d = r * sides + i, r * sides + j, (r + 1) * sides + j, (r + 1) * sides + i
                faces.append(((a, b, c, d) if up else (d, c, b, a), paint(r, i), flags))
        for end, r in ((0, 0), (1, len(rings) - 1)):
            if not cap[end]:
                continue
            loop = [r * sides + i for i in range(sides)]
            if (end == 0) == up:
                loop.reverse()
            faces.append((tuple(loop), paint(max(r - 1, 0) if end else 0, 0), flags))
        if axis == "x":
            pts = [(z, x, y) for x, y, z in pts]
        elif axis == "y":
            pts = [(y, z, x) for x, y, z in pts]
        self.add(bone, pts, faces)

    def box(self, bone, lo, hi, color, flags=0):
        p = [(x, y, z) for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])]
        q = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        self.add(bone, p, [(f, color, flags) for f in q], True)

    def shard(self, bone, at, tip, width, color, flags=0):
        """Cristal: piramide de tres lados de `at` ate `tip`."""
        at, tip = np.array(at, float), np.array(tip, float)
        d = tip - at
        side = np.cross(d, (0, 0, 1) if abs(d[2]) < abs(d[0]) + abs(d[1]) else (1, 0, 0))
        side /= np.linalg.norm(side)
        other = np.cross(d, side)
        other /= np.linalg.norm(other)
        ring = [at + width * (side * math.cos(a) + other * math.sin(a)) for a in (0, 2.094, 4.189)]
        self.add(bone, ring + [tip], [((0, 1, 3), color, flags), ((1, 2, 3), color, flags), ((2, 0, 3), color, flags)], True)

    def clip(self, name, seconds, make, loop=True, fps=15):
        """make(t de 0 a 1) -> ({osso: (rx, ry, rz)}, (x, y, z))."""
        n = max(2, round(seconds * fps))
        rows = []
        for f in range(n):
            pose, root = make(f / n if loop else f / (n - 1))
            row = [round(v * 2048) for v in root]
            for b in self.names:
                row += [round(v / 360 * 65536) for v in pose.get(b, (0, 0, 0))]
            rows.append([(v + 32768) % 65536 - 32768 for v in row])
        self.clips.append((name, fps, loop, rows))


def write_pack(path, meshes):
    """meshes = {nome: Mesh}. Devolve o indice que vai no JSON do jogo."""
    head = 8 + 44 * len(meshes)
    blob, table, index = bytearray(), [], {}
    for name, m in meshes.items():
        assert len(m.bones) <= 24 and len(m.verts) <= 2048, name
        at = []
        at.append(head + len(blob))
        for b in m.bones:
            blob += struct.pack("<i3f", *b)
        at.append(head + len(blob))
        for p, n, b in m.verts:
            blob += struct.pack("<3h3bB2x", *(round(v * 2048) for v in p), *(round(v * 127) for v in n), b)
        blob += bytes(-len(blob) % 4)
        at.append(head + len(blob))
        for a, b, c, col, fl in m.faces:
            blob += struct.pack("<3H4B", a, b, c, *col, fl)
        blob += bytes(-len(blob) % 4)
        at.append(head + len(blob))
        data = head + len(blob) + 16 * len(m.clips)
        body = bytearray()
        for _, fps, loop, rows in m.clips:
            blob += struct.pack("<4I", len(rows), fps, loop, data + len(body))
            for r in rows:
                body += struct.pack("<%dh" % len(r), *r)
            body += bytes(-len(body) % 4)
        blob += body
        radius = max((float(np.linalg.norm(p)) for p, _, _ in m.verts), default=0)
        radius += max((float(np.linalg.norm(b[1:])) * 3 for b in m.bones[1:]), default=0)
        # Corte entre pecas inteiras, perto da metade: cada nucleo faz um lado.
        cut = min(m.cuts, key=lambda c: abs(2 * c[1] - len(m.faces)))
        table.append(struct.pack("<10If", len(m.bones), len(m.verts), len(m.faces), len(m.clips), *at, *cut, radius))
        index[name] = {"id": len(index), "tris": len(m.faces), "bones": {b: i for i, b in enumerate(m.names)},
                       "clips": {c[0]: {"id": i, "ms": round(1000 * len(c[3]) / c[1]), "loop": c[2]} for i, c in enumerate(m.clips)}}
    path.write_bytes(struct.pack("<2I", 0x314D3343, len(meshes)) + b"".join(table) + bytes(blob))
    return index
