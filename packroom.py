"""Comprime um comodo assado para o formato C3R1 e devolve os dados do jogo.

Cor em 256 tons por camera, com difusao de erro. Profundidade como 1/z de 16
bits, guardada pela segunda diferenca de cada linha. Os dois passam por LZ4.
"""
import ctypes, json, struct
import numpy as np
from PIL import Image

W, H, NEAR = 800, 600, 0.4
_lz4 = ctypes.CDLL("liblz4.so.1")


def lz4(data):
    room = _lz4.LZ4_compressBound(len(data))
    out = ctypes.create_string_buffer(room)
    n = _lz4.LZ4_compress_HC(bytes(data), out, len(data), room, 12)
    assert n > 0
    return out.raw[:n]


def view_data(view):
    """Mesmo eixo do renderizador em vistas assadas em processos separados."""
    right = np.array(view["right"][:2], float)
    right /= np.linalg.norm(right)
    return {"name":view["name"], "zone":view["zone"], "right":right.round(7).tolist()}


def palette565(image):
    """Escolhe ate 256 cores distintas diretamente no espaco do painel."""
    rgb = np.asarray(image, dtype=np.uint16).reshape(-1, 3)
    r, g, b = ((rgb * np.array([31, 63, 31], np.uint16) + 127) // 255).T
    counts = np.bincount(r << 11 | g << 5 | b)
    codes = np.flatnonzero(counts)
    points = np.stack([codes >> 11, codes >> 5 & 63, codes & 31], axis=1)
    # Comecar pela moda e corrigir o maior erro restante. A raiz do peso
    # preserva letreiros e reflexos raros. Um passo R/B vale dois passos G.
    weights = np.sqrt(counts[codes])
    nearest = np.full(len(codes), np.inf)
    colors = np.zeros((256, 3), int)
    colors[0] = points[weights.argmax()]
    for i in range(1, min(256, len(codes))):
        dr, dg, db = (points - colors[i - 1]).T
        np.minimum(nearest, 4 * dr*dr + dg*dg + 4 * db*db, out=nearest)
        colors[i] = points[(weights * nearest).argmax()]
    return colors.T


def pack_room(folder, path, resolution=(W, H), *, room=None, read_depth=None, optimize_565=False,
              depth_step=1, dither=1.0):
    """Permite ao editor fornecer a matriz da camera e seu leitor de profundidade.

    depth_step arredonda o 1/z. O passo 4 vale perto de 1 cm a 8 m.
    dither de 0 a 1 suaviza a difusao de erro. O ruido menor comprime melhor.
    """
    W, H = resolution
    if not (0 < W <= 800 and 0 < H <= 600):
        raise ValueError("Resolucao fora do limite C3D")
    if room is None:
        room = json.loads((folder / "room.json").read_text())
    head, body, views = [], bytearray(), []
    base = 16 + len(room["views"]) * 580
    raw = 0
    for i, v in enumerate(room["views"]):
        if "right" not in v:
            v = json.loads((folder / ("%d.json" % i)).read_text())
        views.append(view_data(v))
        image = Image.open(folder / ("%d.png" % i)).convert("RGB")
        if image.size != resolution:
            raise ValueError("Refaca o bake em %dx%d" % resolution)
        if optimize_565:
            r, g, b = palette565(image)
        else:
            tones = image.quantize(256, Image.Quantize.MEDIANCUT, kmeans=3)
            pal = np.array(tones.getpalette("RGB"), int).reshape(-1, 3)
            pal = np.vstack([pal, np.zeros((256 - len(pal), 3), int)])
            r, g, b = np.rint(pal[:, 0] * 31 / 255).astype(int), np.rint(pal[:, 1] * 63 / 255).astype(int), np.rint(pal[:, 2] * 31 / 255).astype(int)
        # O pontilhado precisa mirar as cores que o painel mostra de fato.
        real = np.stack([r * 255 / 31, g * 255 / 63, b * 255 / 31], 1).round().astype(np.uint8)
        table = Image.new("P", (1, 1))
        table.putpalette(real.tobytes())
        if dither < 1:
            near = real[np.array(image.quantize(palette=table, dither=Image.Dither.NONE))]
            image = Image.fromarray(np.rint(near+(np.asarray(image, float)-near)*dither).astype(np.uint8))
        index = np.array(image.quantize(palette=table, dither=Image.Dither.FLOYDSTEINBERG), np.uint8)
        z = read_depth(i) if read_depth is not None else np.load(folder / ("%d.npy" % i))
        if z.shape != (H, W):
            raise ValueError("Profundidade nao corresponde a imagem")
        near = np.where(z > 0, np.clip(np.rint(65535 * NEAR / np.maximum(z, 1e-3)), 0, 65535), 0).astype(np.int64)
        near = (near + depth_step//2) // depth_step * depth_step
        near = np.where(z > 0, np.clip(near, depth_step, 65536-depth_step), 0)
        step = np.diff(near, axis=1, prepend=0)
        second = np.diff(step, axis=1, prepend=0)
        color, depth = lz4(index.tobytes()), lz4((second & 0xFFFF).astype("<u2").tobytes())
        at = base + len(body)
        body += color + bytes(-len(color) % 4)
        at2 = base + len(body)
        body += depth + bytes(-len(depth) % 4)
        head.append(struct.pack("<13f4I", *v["eye"], *v["right"], *v["up"], *v["fwd"], v["focal"], at, len(color), at2, len(depth))
                    + (r << 11 | g << 5 | b).astype("<u2").tobytes())
        raw += W * H * 4
    path.write_bytes(struct.pack("<4I", 0x31523343, len(head), W, H) + b"".join(head) + bytes(body))
    data = {k: v for k, v in room.items() if k != "views"}
    data["views"] = views
    return data, path.stat().st_size, raw
