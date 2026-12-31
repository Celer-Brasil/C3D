"""Malhas articuladas para o Celer 3D: partes rigidas por osso, cor por face.

Metros, Z para cima, frente em +X e esquerda em +Y. Angulos em graus.
"""
import math, struct
import numpy as np

GLOW, DOUBLE, VERTEX_RGB = 1, 2, 4


def texture565(image, max_size=128, repeat=(True, True), *, mipmaps=0, alpha=None, cutoff=None):
    """C3M2 RGB565, or RGBA4444 for an APP1 material with coverage."""
    from PIL import Image
    if type(max_size) is not int or not 1 <= max_size <= 512:
        raise ValueError("Limite de textura deve ser inteiro entre 1 e 512")
    if type(mipmaps) is not int or not 0 <= mipmaps <= 9:
        raise ValueError("Use de 0 a 9 niveis extras de textura")
    if alpha is not None and not 0 <= alpha <= 1:
        raise ValueError("Fator alfa fora de 0..1")
    if cutoff is not None and (alpha is None or not 0 <= cutoff <= 1):
        raise ValueError("Recorte requer alfa e limite em 0..1")
    image = image.convert("RGBA" if alpha is not None else "RGB")
    image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    clamp = int(not repeat[0]) | int(not repeat[1]) << 1
    if alpha is not None:
        clamp |= 64
    # Cada nivel tem cabecalho C3M2. O leitor antigo usa apenas os bits 0 e 1.
    levels = min(mipmaps, max(image.size).bit_length()-1)
    blob = bytearray()
    for remaining in range(levels, -1, -1):
        blob += bytes(-len(blob) % 4)
        blob += struct.pack("<HHI", *image.size, clamp | remaining << 2)
        channels = np.asarray(image, dtype=np.uint16).transpose(2, 0, 1)
        r, g, b = channels[:3]
        if alpha is None:
            pixels = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
        else:
            coverage = channels[3] * (alpha / 255)
            if cutoff is not None:
                coverage = coverage >= cutoff
            pixels = ((r >> 4) << 12) | ((g >> 4) << 8) | ((b >> 4) << 4) | np.rint(coverage*15).astype(np.uint16)
        blob += pixels.astype("<u2").tobytes()
        if remaining:
            image = image.resize(tuple(max(1, n//2) for n in image.size), Image.Resampling.BOX)
    return bytes(blob)


def _check_texture(texture):
    if not isinstance(texture, bytes) or len(texture) < 8:
        raise ValueError("Use texture565 para criar a textura")
    w, h, mode = struct.unpack_from("<HHI", texture)
    levels = (mode & ~64) >> 2
    if not (1 <= w <= 512 and 1 <= h <= 512 and levels < max(w, h).bit_length()):
        raise ValueError("Textura RGB565 invalida")
    end = 0
    for remaining in range(levels, -1, -1):
        at = (end+3) & ~3
        end = at+8+2*w*h
        if end > len(texture) or struct.unpack_from("<HHI", texture, at) != (w,h,(mode & 67) | remaining << 2):
            raise ValueError("Nivel de textura RGB565 invalido")
        w, h = max(1, w//2), max(1, h//2)
    if end != len(texture):
        raise ValueError("Tamanho de textura RGB565 invalido")


def linear(c):
    """0xRRGGBB como aparece na tela para a cor linear do pacote (gama 2)."""
    return tuple(round(((c >> s & 255) / 255) ** 2 * 255) for s in (16, 8, 0))


class Mesh:
    def __init__(self, bones):
        self.names = [b[0] for b in bones]
        self.bones = [(self.names.index(b[1]) if b[1] else -1, *b[2]) for b in bones]
        self.verts, self.faces, self.clips = [], [], []
        self.uv, self.textures, self.colors = {}, {}, {}
        self.cuts = [(0, 0)]
        self.motion_radius = 0.0

    def add(self, bone, points, faces, flat=False, *, uv=None, texture=None):
        """faces = [(a, b, c[, d]), cor, flags]. Anti-horario visto de fora."""
        if (uv is None) != (texture is None):
            raise ValueError("Forneca uv e texture juntos")
        if texture is not None:
            _check_texture(texture)
            coords = np.rint(np.asarray(uv, dtype=float)*2048)
            if (coords.shape != (len(points), 2) or not np.isfinite(coords).all()
                    or coords.min() < -32768 or coords.max() > 32767):
                raise ValueError("Use um par UV por vertice no intervalo [-16,16)")
            if flat:
                faces = list(faces)
                coords = coords[[i for f in faces for i in f[0]]]
            first, face = len(self.verts), len(self.faces)
        self._add(bone, points, faces, flat)
        if texture is not None:
            self.uv.update(enumerate(coords.astype(int), first))
            self.textures.update(dict.fromkeys(range(face, len(self.faces)), texture))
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
        if len(self.clips) >= 256 or any(c[0] == name for c in self.clips):
            raise ValueError("Limite de 256 clipes ou nome duplicado")
        # Sem repeticao o instante final tambem precisa de uma amostra.
        n = max(2, round(seconds * fps) + int(not loop))
        rows = []
        for f in range(n):
            pose, root = make(f / n if loop else f / (n - 1))
            row = [round(v * 2048) for v in root]
            if any(v < -32768 or v > 32767 for v in row):
                raise ValueError("Deslocamento da raiz fora de C3M1")
            for b in self.names:
                row += [round(v / 360 * 65536) for v in pose.get(b, (0, 0, 0))]
            rows.append([(v + 32768) % 65536 - 32768 for v in row])
        self.clips.append((name, fps, loop, rows))


def write_pack(path, meshes):
    """meshes = {nome: Mesh}. Devolve o indice que vai no JSON do jogo."""
    # Tabela unica por pacote, inclusive quando varias malhas usam a mesma imagem.
    images = dict.fromkeys(t for m in meshes.values() for t in m.textures.values())
    if len(images) > 31:
        raise ValueError("Limite de 31 texturas por pacote")
    head = 8 + 44 * len(meshes) + 4 * len(images)
    blob, table, index = bytearray(), [], {}
    offsets = bytearray()
    for i, image in enumerate(images, 1):
        images[image] = i
        offsets += struct.pack("<I", head + len(blob))
        blob += image
        blob += bytes(-len(blob) % 4)
    for name, m in meshes.items():
        assert len(m.bones) <= 24 and len(m.verts) <= 2048, name
        at = []
        at.append(head + len(blob))
        for b in m.bones:
            blob += struct.pack("<i3f", *b)
        at.append(head + len(blob))
        for p, n, b in m.verts:
            blob += struct.pack("<3h3bB2x", *(round(v * 2048) for v in p), *(round(v * 127) for v in n), b)
        if m.textures:
            for i in range(len(m.verts)):
                blob += struct.pack("<2h", *m.uv.get(i, (0, 0)))
        if m.colors:
            for i in range(len(m.verts)):
                blob += bytes(m.colors.get(i, (255, 255, 255)))
        blob += bytes(-len(blob) % 4)
        at.append(head + len(blob))
        for i, (a, b, c, col, fl) in enumerate(m.faces):
            if fl & VERTEX_RGB and not all(v in m.colors for v in (a,b,c)):
                raise ValueError("Faltam cores de vertices")
            if fl & ~(GLOW | DOUBLE | VERTEX_RGB):
                raise ValueError("Flags de face invalidas")
            if i in m.textures:
                fl |= images[m.textures[i]] << 3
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
        # A esfera acompanha a raiz. Somar os comprimentos de toda a cadeia
        # cobre tambem bracos esticados com mais de tres articulacoes.
        reach = []
        for i, (parent, *offset) in enumerate(m.bones):
            if parent >= i:
                raise ValueError("O osso pai deve vir antes do filho")
            reach.append(reach[parent] + math.hypot(*offset) if parent >= 0 else
                         math.dist(offset, m.bones[0][1:]))
        radius = max((reach[b] + math.hypot(*p) for p, _, b in m.verts), default=0)
        radius += m.motion_radius + 1/2048  # arredondamento das coordenadas do vertice
        # Corte entre pecas inteiras, perto da metade: cada nucleo faz um lado.
        cut = min(m.cuts, key=lambda c: abs(2 * c[1] - len(m.faces)))
        table.append(struct.pack("<10If", len(m.bones), len(m.verts), len(m.faces), len(m.clips), *at, *cut, radius))
        index[name] = {"id": len(index), "tris": len(m.faces), "bones": {b: i for i, b in enumerate(m.names)},
                       "clips": {clip: {"id": i, "ms": round(1000 * (len(rows) - int(not loop)) / fps), "loop": loop}
                                 for i, (clip, fps, loop, rows) in enumerate(m.clips)}}
    magic = b"C3M2" if images else b"C3M1"
    path.write_bytes(struct.pack("<4sI", magic, len(meshes)) + b"".join(table) + offsets + blob)
    return index
