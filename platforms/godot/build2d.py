"""Compila uma árvore de CanvasItems do Godot em um app C3D para CelerOS."""

import argparse
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if __package__:
    from . import rules, script2d, device, native2d, aot
    from . import report as compat_report
    from .dynamics import build_native
    from .archive import archive
    from .noderun import node, run_node
else:
    sys.path.insert(0, str(ROOT))
    from platforms.godot import rules, script2d, device, native2d, aot
    from platforms.godot import report as compat_report
    from platforms.godot.dynamics import build_native
    from platforms.godot.archive import archive
    from platforms.godot.noderun import node, run_node


def rgb565(html):
    r, g, b, a = bytes.fromhex(html)
    return (r >> 3 << 11 | g >> 2 << 5 | b >> 3) if a >= 128 else -1


def rgb(value):
    return ((value >> 11) * 255 // 31, (value >> 5 & 63) * 255 // 63, (value & 31) * 255 // 31)


def paint565(html):
    """RGB565 com arredondamento e o alfa separado, como o perfil ES5 mistura na S31."""
    r, g, b, a = bytes.fromhex(html)
    return (round(r * 31 / 255) << 11 | round(g * 63 / 255) << 5 | round(b * 31 / 255)), a


def style565(style, z):
    """StyleBoxFlat resolvido pelo Godot para o runtime ES5.

    [fundo, alfa, borda, alfa, espessuras lógicas, raios em pixels]. O themed()
    desta lista acrescenta duas posições: fundo e borda achatados contra o que
    fica atrás, para os caminhos sem setAlpha.
    """
    if not style:
        return None
    return [
        *paint565(style["bg"]),
        *paint565(style.get("border", "00000000")),
        [round(v) for v in style.get("widths", [])],
        [round(v * z) for v in style.get("radii", [])],
    ]


def merge_cells(boxes):
    """Fundir vizinhos com mesmas máscaras e direção sem fechar espaços vazios."""
    for axis in (0, 1):

        def key(b):
            return b[4:] + [b[1 - axis], b[3 - axis], b[axis]]

        result = []
        for cell in sorted(boxes, key=key):
            if (
                result
                and key(result[-1])[:-1] == key(cell)[:-1]
                and result[-1][axis] + result[-1][axis + 2] == cell[axis]
            ):
                result[-1][axis + 2] += cell[axis + 2]
            else:
                result.append(cell.copy())
        boxes = result
    return boxes


def sprite_frames(n, images, cache, tint, angle, rotating):
    index = n.get("image", -1)
    if index < 0:
        return
    scale = n.get("sprite_scale", (1, 1))
    if not rotating and not angle and tint == (1, 1, 1, 1) and tuple(scale) == (1, 1):
        return
    key = (index, tuple(scale), tint, None if rotating else angle)
    if key not in cache:
        sprite = images[index]
        if tint != (1, 1, 1, 1):
            sprite = Image.merge(
                "RGBA", [channel.point(lambda v: v * factor) for channel, factor in zip(sprite.split(), tint)]
            )
        size = tuple(max(1, round(d * factor)) for d, factor in zip(sprite.size, scale))
        if max(size) > 2048:
            raise ValueError("Sprite grande demais: " + n["path"])
        sprite = sprite.resize(size, Image.Resampling.NEAREST)
        # O giro físico é contínuo. Amostrar a textura em passos de 11,25°.
        angles = range(32) if rotating else [0]
        cache[key] = []
        for k in angles:
            deg = 360 * k / 32 if rotating else math.degrees(angle)
            cache[key].append(len(images))
            images.append(sprite.rotate(-deg, expand=True, resample=Image.Resampling.NEAREST))
    n["image"] = cache[key][0]
    if rotating:
        n["angles"] = cache[key]


def transparent_key(images, cutoff=128):
    # A chave magenta padrão também pode ser a cor opaca de um jogador.
    colors = set()
    for image in images:
        colors.update(
            (r >> 3 << 11 | g >> 2 << 5 | b >> 3)
            for r, g, b, a in (
                image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()
            )
            if a >= cutoff
        )
    for i in range(65536):
        color = (0xF81F + i) & 0xFFFF
        if color not in colors:
            return color
    raise ValueError("O atlas não dispõe de uma cor livre para a transparência")


def touch_controls(data, spec, *, chords=False):
    sides = spec.split(":")
    if len(sides) != 2 or not spec.strip(": "):
        raise ValueError("--touch espera ações separadas por vírgula em ESQUERDA:DIREITA")
    names = set()
    result = []
    for side, items in enumerate(sides):
        if not items:
            continue
        actions = [a.strip() for a in items.split(",")]
        if len(actions) > 4:
            raise ValueError("Escolha até quatro ações de toque por lado")
        height = min(156, 520 // len(actions))
        for i, name in enumerate(actions):
            action_map = data.get("actions", {})
            keys = name.split("+") if chords and name not in action_map else [name]
            if not all(key in action_map for key in keys) or len(keys) != len(set(keys)) or name in names:
                raise ValueError(f"Ação de toque ausente ou repetida no InputMap: {name!r}")
            names.add(name)
            label = name.split("_")[-1].upper()[:8]
            if name.startswith("reset_"):
                label = "RESET"
            if len(keys) > 1:
                label = "+".join(k.split("_")[-1].upper()[:4] for k in keys)[:10]
            result.append([name, side, 300 - height * len(actions) // 2 + i * height, height, label])
    labels = [button[4] for button in result]
    for button in result:
        if labels.count(button[4]) > 1:
            button[4] = button[0].replace("_", " ").upper()[:10]
    return result


def button_strips(sheet, data):
    """Repetir a textura de botões instanciáveis sem mudar os pixels do atlas original."""
    if not data.get("retained"):
        return sheet
    z = data["scale"]
    strips = {}
    budget = sheet.width * sheet.height + 32768  # no máximo 64 KiB adicionais em RGB565
    for path, root in data["scenes"].items():
        index = root.get("texture_normal", -1)
        if path == data.get("main") or root["type"] != "TextureButton" or index < 0 or index in strips:
            continue
        x, y, w, h = (math.floor(v * z + 0.5) for v in data["images"][index])
        if min(w, h) < 1 or x + w > sheet.width or y + h > sheet.height:
            continue
        count = min(16, 1024 // w)
        width, height = max(sheet.width, w * count), sheet.height + h
        if count < 4 or height > 1024 or width * height > budget:
            continue
        # Copiar após a escala evita diferenças na amostragem de bordas.
        tile = sheet.crop((x, y, x + w, y + h))
        expanded = Image.new("RGB", (width, height), rgb(data["key"]))
        expanded.paste(sheet, (0, 0))
        for k in range(count):
            expanded.paste(tile, (k * w, sheet.height))
        strips[index] = [0, sheet.height / z, w / z, h / z, count]
        sheet = expanded
    if strips:
        data["strips"] = strips
    return sheet


def alpha_masks(alpha, rects, size):
    """Sample coverage at the exact atlas texels, including fractional display scales."""
    sx, sy = size[0] / alpha.width, size[1] / alpha.height
    alpha = alpha.resize(size, Image.Resampling.NEAREST).point(lambda a: round(a * 32 / 255))
    partial = alpha.point(lambda a: 255 if 0 < a < 32 else 0)
    result = {}
    for index, (x, y, w, h) in enumerate(rects):
        left, top = math.floor(x * sx), math.floor(y * sy)
        box = partial.crop((left, top, math.ceil((x+w)*sx), math.ceil((y+h)*sy))).getbbox()
        if not box:
            continue
        x0, y0, x1, y1 = box
        left, top = left + x0, top + y0
        w, h = x1 - x0, y1 - y0
        mask = alpha.crop((left, top, left+w, top+h))
        # A uniform veil or a linear gradient needs at most one scanline.
        dx, dy = 1, w
        if not ImageChops.difference(mask, ImageChops.offset(mask, 1, 0)).getbbox():
            mask = mask.crop((0, 0, 1, h))
            dx, dy = 0, 1
        if not ImageChops.difference(mask, ImageChops.offset(mask, 0, 1)).getbbox():
            mask = mask.crop((0, 0, mask.width, 1))
            dy = 0
        result[index] = (left, top, w, h, dx, dy, mask.tobytes())
    return result


def fit_rect(n, image, z):
    """TextureRect do perfil ES5: stretch_mode, flip e centralizacao viram pixels
    do atlas, no tamanho que o Godot deu ao controle."""
    w, h = (round(v) for v in n["size"])
    iw, ih = image.size
    mode = n.get("stretch_mode", 0)
    if mode == 1 and iw and ih and w > 0 and h > 0:
        tile = Image.new(image.mode, (w, h))
        for y in range(0, h, ih):
            for x in range(0, w, iw):
                tile.paste(image, (x, y))
        image = tile
    elif mode in (0, 4, 5, 6) and iw and ih and w > 0 and h > 0:
        if mode == 0:
            size = (w, h)
        else:
            ratio = (min if mode in (4, 5) else max)(w / iw, h / ih)
            size = (max(1, round(iw * ratio)), max(1, round(ih * ratio)))
        if size != (iw, ih):
            if max(size) * z > 1024:
                raise ValueError(n.get("path", "TextureRect") + ": TextureRect excede o atlas")
            image = image.resize(size, Image.Resampling.BILINEAR)
        if mode in (5, 6):
            n["offset"] = [round((w - size[0]) / 2), round((h - size[1]) / 2)]
        if mode == 6:
            left, top = (size[0] - w) // 2, (size[1] - h) // 2
            image = image.crop((left, top, left + w, top + h))
            n["offset"] = [0, 0]
    elif mode == 3:
        n["offset"] = [round((w - iw) / 2), round((h - ih) / 2)]
    if n.get("flip_h"):
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if n.get("flip_v"):
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    n.pop("stretch_mode", None)
    n.pop("expand_mode", None)
    n.pop("flip_h", None)
    n.pop("flip_v", None)
    return image


def crop_viewport(n, image, origin, view, locked):
    """TextureRect do perfil ES5 que sai da tela: só a parte visível vai ao
    atlas e o resto vira deslocamento do controle. Vale só para controle
    parado, fora de rolagem e de SubViewport."""
    if locked or any("clips" in ch for ch in n["children"]):
        return image
    w, h = (round(v) for v in n["size"])
    shift = n.get("offset") or [0, 0]
    if image.size != (w, h) or shift[0] or shift[1]:
        return image
    x, y = origin
    box = (max(0, -x), max(0, -y), min(w, view[0] - x), min(h, view[1] - y))
    if box[2] - box[0] <= 0 or box[3] - box[1] <= 0 or box == (0, 0, w, h):
        return image
    n["offset"] = [box[0], box[1]]
    return image.crop(box)


def nine_patch(n, image, z):
    """NinePatchRect do perfil ES5: as nove fatias viram uma imagem do atlas, no
    tamanho que o Godot deu ao controle. Como no Godot, os cantos ficam no
    tamanho da textura; bordas e centro esticam (STRETCH), repetem no tamanho
    natural cortando a ultima (TILE) ou repetem vezes inteiras escalonadas
    (TILE_FIT). O centro some com draw_center = false."""
    w, h = (round(v) for v in n["size"])
    if w <= 0 or h <= 0:
        n["image"] = -1
        return None
    if max(w, h) * z > 1024:
        raise ValueError(n.get("path", "NinePatchRect") + ": NinePatchRect excede o atlas")
    # Regiao vazia, o padrao do Godot: a textura inteira.
    x, y, rw, rh = n.get("region") or [0, 0, 0, 0]
    if rw <= 0 or rh <= 0:
        x, y, rw, rh = 0, 0, *image.size
    src = image.crop((round(x), round(y), round(x) + round(rw), round(y) + round(rh)))
    rw, rh = src.size

    def cuts(a, b, span, room):
        """Trechos [borda, centro, borda] de um eixo na textura e no controle.
        Controle menor que as margens: as bordas encolhem juntas."""
        a, b = min(max(0, round(a)), span), min(max(0, round(b)), span)
        if a + b > room:
            a, b = min(room, round(a * room / (a + b))), 0
            b = room - a
        return [a, span - a - b, b], [a, room - a - b, b]

    src_x, dst_x = cuts(n.get("patch_margin_left", 0), n.get("patch_margin_right", 0), rw, w)
    src_y, dst_y = cuts(n.get("patch_margin_top", 0), n.get("patch_margin_bottom", 0), rh, h)
    modes = (n.get("axis_stretch_horizontal", 0), n.get("axis_stretch_vertical", 0))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    def place(cell, box):
        """Preencher box com a fatia, sem invadir a fatia vizinha."""
        cw, ch = box[2:]

        def edges(mode, span, natural):
            """Repeticoes de um eixo: TILE fica no tamanho natural e corta a
            ultima; as outras dividem o espaco exato, sem fresta entre elas."""
            if mode == 1:
                count = math.ceil(span / natural)
                return [k * natural for k in range(count)] + [span]
            count = max(1, math.floor(span / natural + 0.5)) if mode == 2 else 1
            return [round(k * span / count) for k in range(count + 1)]

        xs, ys = edges(modes[0], cw, cell.width), edges(modes[1], ch, cell.height)
        part = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        for ty in range(len(ys) - 1):
            for tx in range(len(xs) - 1):
                piece = cell
                size = (xs[tx + 1] - xs[tx], ys[ty + 1] - ys[ty])
                if size[0] < cell.width and modes[0] == 1:
                    piece = piece.crop((0, 0, size[0], piece.height))
                if size[1] < cell.height and modes[1] == 1:
                    piece = piece.crop((0, 0, piece.width, size[1]))
                if piece.size != size:
                    piece = piece.resize(size, Image.Resampling.BILINEAR)
                part.paste(piece, (xs[tx], ys[ty]), piece)
        out.paste(part, box[:2], part)

    for j in range(3):
        for i in range(3):
            sx, sy, dx, dy = sum(src_x[:i]), sum(src_y[:j]), sum(dst_x[:i]), sum(dst_y[:j])
            if min(src_x[i], src_y[j], dst_x[i], dst_y[j]) <= 0:
                continue
            if i == 1 and j == 1 and n.get("draw_center") is False:
                continue
            place(src.crop((sx, sy, sx + src_x[i], sy + src_y[j])), (dx, dy, dst_x[i], dst_y[j]))
    return out


def tint_layer(image, html):
    """Multiplicar o tom como o Godot; devolve a mesma imagem quando e branco."""
    if html in ("ffffff", "ffffffff", ""):
        return image
    r, g, b = (int(html[i:i + 2], 16) for i in (0, 2, 4))
    if (r, g, b) == (255, 255, 255):
        return image
    lut = []
    for channel, factor in zip(range(3), (r / 255, g / 255, b / 255)):
        lut.extend(min(255, round(v * factor)) for v in range(256))
    return Image.merge(image.mode, [channel.point(lut[i * 256:(i + 1) * 256] if i < 3 else None)
                                   for i, channel in enumerate(image.split())])


def skyline(images, limit):
    """Empacotar por linha do horizonte, da altura maior para a menor: cada
    imagem pousa no ponto mais baixo e mais à esquerda. As prateleiras de
    antes deixavam a largura que sobrava ao lado das imagens grandes vazia."""
    rects = [None] * len(images)
    edges = [(0, 0, limit)]
    for index in sorted(range(len(images)), key=lambda i: (-images[i].height, -images[i].width)):
        im = images[index]
        if im.width > limit:
            raise ValueError("Atlas 2D maior que 1024 × 1024")
        # A margem de 4 px só separa vizinhos: a imagem da largura toda
        # (limite) encosta na borda direita sem estourar o atlas.
        w = min(im.width + 4, limit)
        best = None
        for i, (sx, sy, _) in enumerate(edges):
            if sx + w > limit:
                continue
            y, j = sy, i
            while j < len(edges) and edges[j][0] < sx + w:
                y = max(y, edges[j][1])
                j += 1
            if best is None or (y, sx) < best:
                best = (y, sx)
        if best is None:
            raise ValueError("Atlas 2D maior que 1024 × 1024")
        y, x = best
        rects[index] = [x, y, im.width, im.height]
        top = y + im.height + 4
        cut = []
        for ex, ey, ew in edges:
            left, right = max(ex, x), min(ex + ew, x + w)
            if left < right:
                if ex < left:
                    cut.append((ex, ey, left - ex))
                if right < ex + ew:
                    cut.append((right, ey, ex + ew - right))
            else:
                cut.append((ex, ey, ew))
        merged = []
        for ex, ey, ew in sorted(cut + [(x, top, w)]):
            if merged and merged[-1][1] == ey and merged[-1][0] + merged[-1][2] == ex:
                merged[-1] = (merged[-1][0], ey, merged[-1][2] + ew)
            else:
                merged.append((ex, ey, ew))
        edges = merged
    return rects


def atlas(data, app, sources=""):
    # O compile_all apaga data["scripts"]; o build passa o texto junto.
    sources = sources or "\n".join(data.get("scripts", {}).values())
    w, h = data["size"]
    if min(w, h) <= 0:
        raise ValueError("Viewport 2D inválida")
    ratio = min((800 if data.get("touch") else 1024) / w, 600 / h)
    z = min(int(ratio), 4) if ratio >= 1 else ratio
    clear = bytes.fromhex(data["background"])[:3]
    data.update(scale=z, background=rgb565(data["background"]), key=0xF81F)
    images = [Image.open(io.BytesIO(base64.b64decode(s))).convert("RGBA") for s in data["images"]]
    fonts = {}
    cache = {}

    # nativeScreen composes both layers before the buffer swap. Bake the
    # fallback label glyphs into the same atlas as sprites for this path.
    fallback = {}

    def project_codes():
        """Letras fora da ASCII que os textos e literais do projeto exibem."""
        found = set()

        def scan(text):
            found.update(ord(ch) for ch in text if ord(ch) > 126)
            found.update(int(h, 16) for h in re.findall(r"\\u([0-9a-fA-F]{4})", text) if int(h, 16) > 126)

        def texts(n):
            if isinstance(n.get("text"), str):
                scan(n["text"])
            for child in n["children"]:
                texts(child)
        for root in [*data["scenes"].values(), *data.get("constructors", {}).values()]:
            texts(root)
        for literal in re.findall(r"""["']((?:[^"'\\\n]|\\.)*)["']""", sources):
            scan(literal)
        return found

    def canvas_font(size, color, codes=None):
        size = max(6, round(size))
        # O APP1 lê a folha por first/cols/rows, com as 224 células. No ES5 a
        # folha traz só a ASCII imprimível e os acentos que o projeto usa:
        # cada tamanho e cor custam menos da metade do atlas.
        subset = None if data.get("app1") else (sorted(set(codes)) if codes else
                                                 list(range(32, 127)) + sorted(project_codes()))
        key = (size, color, tuple(subset) if subset else None)
        if key not in fallback:
            # Rasterize small HUD glyphs at their actual screen size. Sampling
            # alternate columns of the original font erases thin strokes.
            small = data.get("app1") and data.get("bullet") and z < 1 and size * z <= 10
            face = ImageFont.truetype("DejaVuSansMono.ttf", max(8, round(size*z)) if small else size)
            cw, ch = math.ceil(face.getlength("W")), sum(face.getmetrics())
            if subset:
                rows = max(1, math.ceil(len(subset) / 16))
                sheet = Image.new("RGBA", (16*cw, rows*ch))
                draw = ImageDraw.Draw(sheet)
                for i, code in enumerate(subset):
                    draw.text(((i % 16)*cw, (i // 16)*ch), chr(code), font=face, fill=color)
            else:
                rows = 14
                sheet = Image.new("RGBA", (16*cw, 14*ch))
                draw = ImageDraw.Draw(sheet)
                for code in range(32, 256):
                    if 127 <= code < 160:
                        continue
                    draw.text(((code%16)*cw, (code//16-2)*ch), chr(code), font=face, fill=color)
            if small:
                sheet = sheet.resize((16*round(cw/z), rows*round(ch/z)), Image.Resampling.NEAREST)
            info = dict(image=len(images), cols=16, rows=rows, first=32)
            if subset:
                info["codes"] = list(subset)
            fallback[key] = info
            images.append(sheet)
        return fallback[key].copy()

    if data.get("bullet") and not data.get("app1") and data.get("touch"):
        data["padFont"] = canvas_font(14/z, "white", sorted({32} | {ord(ch) for b in data["touch"] for ch in b[4]}))

    # Only replace the original atlas entry if no other node uses it.
    uses = {}
    textures = []
    def count_images(n):
        if n["type"] == "TextureRect":
            textures.append(n)
        for key in ("image", "texture_normal", "texture_pressed", "texture_hover",
                    "texture_hover_pressed", "texture_disabled"):
            if n.get(key, -1) >= 0:
                uses[n[key]] = uses.get(n[key], 0) + 1
        for child in n["children"]:
            count_images(child)

    if data.get("bullet") or data.get("app1"):
        for root in [*data["scenes"].values(), *data.get("constructors", {}).values()]:
            count_images(root)
    # A fixed full-screen 3D backdrop can still be filtered and flipped once
    # on the host. Keep source texels for everything that can change at runtime.
    dynamic_rects = bool(data.get("app1") and textures and (
        not data.get("bullet")
        or any(t.get("stretch_mode") or t.get("size") != data["size"] or t.get("expand_mode")
               for t in textures)
        or any(re.search(r"\b(?:size(?!\s*\()|set_size|\w*flip\w*|\w*stretch_mode|\w*expand_mode)\b", src)
               for src in data["scripts"].values())
    ))
    if dynamic_rects:
        data["texture_rects"] = True

    def prepare(n, tint=(1, 1, 1, 1), angle=0, rotating=False, origin=(0, 0), locked=False):
        tint = tuple(a * b for a, b in zip(tint, n.pop("tint", (1, 1, 1, 1))))
        position = n.get("position") or [0, 0]
        origin = (origin[0] + position[0], origin[1] + position[1])
        locked = locked or "scroll_bars" in n or n.get("clip_contents") or n["type"].startswith("SubViewport")
        angle += 0 if n.get("spatial") else n.get("rotation", 0)
        if "tile_boxes" in n:
            n["tile_boxes"] = merge_cells(n["tile_boxes"])
        # Perfil ES5: o runtime nao estica nem inverte. Resolver no atlas.
        if not data.get("app1") and n["type"] == "TextureRect" and n.get("image", -1) >= 0 and n.get("size"):
            index = n["image"]
            fitted = crop_viewport(n, fit_rect(n, images[index], z), origin, data["size"], locked)
            if fitted is not images[index]:
                if uses.get(index) == 1:
                    images[index] = fitted
                else:
                    images.append(fitted)
                    uses[len(images) - 1] = 1
                    n["image"] = len(images) - 1
        if not data.get("app1") and n["type"] == "NinePatchRect" and n.get("image", -1) >= 0 and n.get("size"):
            fitted = nine_patch(n, images[n["image"]], z)
            if fitted is not None:
                images.append(fitted)
                uses[len(images) - 1] = 1
                n["image"] = len(images) - 1
        if not data.get("app1") and isinstance(n.get("progress_layers"), list):
            tints = n.pop("progress_tints", [])
            margins = n.pop("progress_margins", None)
            for k, index in enumerate(n["progress_layers"]):
                if index is None or index < 0:
                    n["progress_layers"][k] = -1
                    continue
                layer = tint_layer(images[index], tints[k] if k < len(tints) else "ffffff")
                if margins and n.get("size"):
                    # nine_patch_stretch: cada camada em nove fatias no tamanho do
                    # controle, como o NinePatchRect. O runtime carimba no tamanho natural.
                    stretched = nine_patch(dict(n, patch_margin_left=margins[0], patch_margin_top=margins[1],
                                                patch_margin_right=margins[2], patch_margin_bottom=margins[3]), layer, z)
                    if stretched is not None:
                        layer = stretched
                if layer is not images[index]:
                    images.append(layer)
                    n["progress_layers"][k] = len(images) - 1
        if data.get("bullet") and not dynamic_rects and n["type"] == "TextureRect" and n.get("image", -1) >= 0:
            index = n["image"]
            image = images[index]
            if n.get("stretch_mode") == 0 and min(n["size"]) > 0:
                size = tuple(round(v) for v in n["size"])
                if max(size)*z > 1024:
                    raise ValueError(n["path"] + ": TextureRect excede o atlas")
                image = image.resize(size, Image.Resampling.BILINEAR)
            if n.get("flip_h"):
                image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if n.get("flip_v"):
                image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            if uses[index] == 1:
                images[index] = image
            elif image is not images[index]:
                n["image"] = len(images)
                images.append(image)
        if n.get("type") == "Sprite2D":
            if n.get("frames") and (tint != (1, 1, 1, 1) or angle or rotating):
                raise ValueError(n["path"] + ": sprites com quadros não aceitam tint ou rotação na S31")
            sprite_frames(n, images, cache, tint, angle, rotating)
        rotating = rotating or n["type"] == "RigidBody2D" or any(
            t[2] == "rotation" and t[0] == "."
            for ch in n["children"]
            for clip in ch.get("clips", {}).values()
            for t in clip["tracks"]
        )
        font = n.get("font")
        if "ui_font" not in n and not font and (data.get("bullet") or (data.get("app1") and (n["type"]=="Label" or n.get("text")))) and "font_size" in n:
            size = n["font_size"]
            if data.get("bullet") and n["type"] == "Button":
                size = max(size, min(13/z, n["size"][1]*0.7))
            n["font"] = canvas_font(size, "#" + n["color"])
        elif font:
            key = (font["image"], n["color"])
            if key not in fonts:
                original = images[font["image"]]
                tinted = Image.new("RGBA", original.size, tuple(bytes.fromhex(n["color"])))
                tinted.putalpha(original.getchannel("A"))
                fonts[key] = len(images)
                images.append(tinted)
            font["image"] = fonts[key]
        for k in ("color", "border", "bg", "fill"):
            if k in n:
                n[k] = rgb565(n[k])
        for child in n["children"]:
            prepare(child, tint, angle, rotating, origin, locked)
        # O APP1 estica cada camada em execução: a textura original é menor
        # que a fusão. No ES5 cada camada é ampliada no atlas, e fundir economiza.
        if not data.get("app1"):
            bake_layers(n)

    def cited(name):
        """O script alcança o nó por $, % ou get_node; a palavra solta num texto não conta."""
        return re.search(r"(?:[$%%][\w/]*\b%s\b|(?:get_node\w*|find_child\w*|has_node\w*)\(\s*\"[^\"]*\b%s\b)"
                         % (re.escape(name), re.escape(name)), sources)

    def bake_layers(n):
        """Camadas TextureRect paradas sob um Control sem script viram uma
        imagem só, no tamanho do controle. Cada camada ampliada custava uma
        área inteira do atlas. Só vale quando nenhum script cita as camadas."""
        children = n["children"]
        if (len(children) < 2 or n["type"] != "Control" or n.get("script") or n.get("scroll_bars")
                or n.get("clip_contents") or not n.get("visible", True) or not n.get("size")
                or min(n["size"]) <= 0 or max(n["size"]) * z > 1024):
            return
        for child in children:
            if (child["type"] != "TextureRect" or child.get("image", -1) < 0 or child["children"]
                    or not child.get("visible", True) or child.get("rotation") or child.get("angles")
                    or cited(child.get("name", ""))):
                return
        w, h = (round(v) for v in n["size"])
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for child in children:
            image = images[child["image"]]
            x = round(child.get("position", [0, 0])[0] + (child.get("offset") or [0, 0])[0])
            y = round(child.get("position", [0, 0])[1] + (child.get("offset") or [0, 0])[1])
            box = (max(0, -x), max(0, -y), min(image.width, w - x), min(image.height, h - y))
            if box[2] > box[0] and box[3] > box[1]:
                out.alpha_composite(image.crop(box), (max(0, x), max(0, y)))
        for child in children:
            images[child["image"]] = Image.new("RGBA", (1, 1))
        images.append(out)
        n["children"] = [dict(name="Layers", type="TextureRect", path=n.get("path", "") + "/Layers", visible=True,
                              image=len(images) - 1, position=[0, 0], size=[w, h], children=[])]

    for root in data["scenes"].values():
        prepare(root)
    for prototype in data.get("constructors", {}).values():
        prepare(prototype)

    # O tema padrão do Godot 4 é semitransparente. Onde o runtime tiver
    # System.setAlpha, o ES5 mistura na tela; nos outros caminhos usa a cor já
    # achatada contra o que o Godot pinta atrás. Os ícones do tema (CheckBox,
    # grabber) passam pelo mesmo fundo porque o atlas só conhece recorte binário.
    flattened = set()

    def themed(n, under):
        def mix(html):
            r, g, b, a = bytes.fromhex(html)
            t = a / 255
            return tuple(c * t + u * (1 - t) for c, u in zip((r, g, b), under))

        def pack(info):
            if not info:
                return None
            flat = lambda html: paint565("".join(f"{round(c):02x}" for c in mix(html)) + "ff")[0]
            return style565(info, z) + [flat(info["bg"]), flat(info.get("border", "000000ff"))]

        own = None
        if n.get("styles"):
            # Os filhos veem o fundo do estado normal, como no editor.
            own = mix(n["styles"][0]["bg"]) if n["styles"][0] else None
            packed = [pack(info) for info in n["styles"]]
            if n["type"] == "ProgressBar" and own is not None and n["styles"][1]:
                packed[1] = pack(progress_fill(n["styles"], under))
            n["styles"] = packed
        if "slider" in n:
            slider = n["slider"]
            n["slider"] = {
                k: pack(v) if k in ("track", "area", "area_hi") else
                [round(a * z) for a in v] if k.endswith("_size") else v
                for k, v in slider.items()
            }
        if "inks" in n:
            # A fonte do sistema é opaca: a cor do estado já vem achatada no fundo.
            n["inks"] = [paint565("".join(f"{round(v):02x}" for v in mix(c)) + "ff")[0] for c in n["inks"]]
        if n["type"] == "ColorRect" and n.get("color", -1) >= 0:
            own = rgb(n["color"])
        icons = list(n.get("icon_states", []))
        if "slider" in n:
            icons += list(n["slider"]["grabber"])
        for index in icons:
            if index < 0 or index in flattened:
                continue
            flattened.add(index)
            if any(images[index].getchannel("A").histogram()[4:252]):
                base = Image.new("RGBA", images[index].size, tuple(round(c) for c in under) + (255,))
                base.alpha_composite(images[index])
                images[index] = base.convert("RGB").convert("RGBA")
        for child in n["children"]:
            themed(child, own or under)

    # O APP1 lê os estilos em sua própria forma (aot/ui.py); só o ES5 compacta aqui.
    for root in ([] if data.get("app1") else [*data["scenes"].values(), *data.get("constructors", {}).values()]):
        themed(root, clear)
    cutoff = 4 if data.get("app1") else 128  # first nonzero 5-bit blend weight
    data["key"] = transparent_key(images, cutoff)
    import os as _os
    rects = skyline(images, math.floor(1024 / z))
    width = max((x + w for x, y, w, h in rects), default=1)
    height = max(1, max((y + h for x, y, w, h in rects), default=1))
    if width * z > 1024 or height * z > 1024:
        raise ValueError("Atlas 2D maior que 1024 × 1024")
    sheet = Image.new("RGB", (width, height), rgb(data["key"]))
    alpha = None
    for im, (x, y, w, h) in zip(images, rects):
        channel = im.getchannel("A")
        sheet.paste(im, (x, y), channel.point(lambda a: 255 if a >= cutoff else 0))
        if data.get("app1") and any(channel.histogram()[4:252]):
            if alpha is None:
                alpha = Image.new("L", sheet.size)
            alpha.paste(channel, (x, y))
    data.update(images=rects, atlas=[max(1, round(width * z)), max(1, round(height * z))])
    sheet = sheet.resize(data["atlas"], Image.Resampling.NEAREST)
    if alpha is not None:
        data["atlas_alpha"] = alpha_masks(alpha, rects, data["atlas"])
    original = sheet
    sheet = button_strips(sheet, data)
    path = app / "atlas.png"
    sheet.save(path)
    if data.get("atlas_alpha") and data.get("bullet"):
        # APP1 packs this temporary file itself, preserving each layer's colors.
        return
    if data.get("bullet") and path.stat().st_size>64*1024:
        # Keep the RGB565 transparency key exact when quantizing large menus.
        key = rgb(data["key"])
        r, g, b = ImageChops.difference(sheet, Image.new("RGB", sheet.size, key)).split()
        mask = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(lambda a: 255 if a == 0 else 0)
        for colors in (63, 31, 15):
            indexed = sheet.quantize(colors, dither=Image.Dither.NONE)
            palette = indexed.getpalette()[:colors*3]
            indexed.putpalette(palette + [0]*(colors*3-len(palette)) + list(key))
            indexed.paste(colors, mask=mask)
            indexed.save(path, optimize=True)
            if path.stat().st_size <= 72*1024:
                break
    if sheet is not original and path.stat().st_size > 128 * 1024:
        sheet = original
        del data["strips"]
        sheet.save(path)
    data["atlas"] = list(sheet.size)
    if path.stat().st_size > 128 * 1024:
        # Descartar só os bits que a tela RGB565 também descarta.
        table = [round((x >> 3) * 255 / 31) for x in range(256)]
        green = [round((x >> 2) * 255 / 63) for x in range(256)]
        sheet = sheet.point(table + green + table)
        if sheet.getcolors(256) is not None:
            sheet = sheet.quantize(colors=256, dither=Image.Dither.NONE)
        sheet.save(path, optimize=True)


def compact_module(data, digits=6):
    """O require() da S31 recusa módulo acima de 256 KB. Os números saem com
    seis dígitos significativos (1 µm no metro) e cada lista numérica grande
    repetida, como a malha de colisão de cinco pistas iguais, vira uma
    variável só, citada pelo nome."""
    shared, index = [], {}

    def numeric(v):
        return (isinstance(v, list) and len(v) >= 64 and v and isinstance(v[0], list)
                and all(isinstance(x, list) and len(x) == len(v[0]) and
                        all(isinstance(e, (int, float)) and not isinstance(e, bool) for e in x) for x in v))

    def narrow(v):
        if isinstance(v, float):
            return float(f"{v:.{digits}g}") if math.isfinite(v) else v
        if isinstance(v, list):
            v = [narrow(x) for x in v]
            if numeric(v):
                key = tuple(tuple(x) for x in v)
                if key not in index:
                    index[key] = len(shared)
                    shared.append(v)
                return "\x00s" + str(index[key])
            return v
        if isinstance(v, dict):
            return {k: narrow(x) for k, x in v.items()}
        return v

    text = json.dumps(narrow(data), separators=(",", ":"))
    for i in range(len(shared)):
        text = text.replace('"\\u0000s%d"' % i, "S%d" % i)
    head = "".join("var S%d=%s;" % (i, json.dumps(v, separators=(",", ":"))) for i, v in enumerate(shared))
    return head + "module.exports=" + text + ";\n"


def preview(app, data, ms, dest):
    with tempfile.TemporaryDirectory() as tmp:
        for f in ("tree.js", "draw.js", "scenes.js"):
            shutil.copy2(app / f, tmp)
        if data.get("engines"):
            build_native.build(data["engines"], Path(tmp) / "world.node", host=True)
        script = Path(tmp) / "preview.js"
        shutil.copy2(HERE / "preview2d.js", script)
        generated = run_node([script, ms], timeout=30)
        if generated is None:
            raise ValueError("A previa 2D nao respondeu.")
        generated.check_returncode()
        proc = generated
    commands = json.loads(proc.stdout)
    if data.get("bullet"):
        from platforms.godot import build as raster
        raster.preview(app, app.parent / "spatial.png", 0, commands.pop()["poses"])
        frame = Image.open(app.parent / "spatial.png").convert("RGB")
    else:
        frame = Image.new("RGB", (1024, 600))
    sheet = Image.open(app / "atlas.png").convert("RGB")
    draw = ImageDraw.Draw(frame)

    def shape(box, color, radius, alpha=255):
        # System.setAlpha mistura na tela; a prévia compõe uma camada RGBA.
        nonlocal frame, draw
        if alpha >= 255:
            if radius > 0:
                draw.rounded_rectangle(box, radius=radius, fill=rgb(color))
            else:
                draw.rectangle(box, fill=rgb(color))
            return
        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        painter = ImageDraw.Draw(layer)
        if radius > 0:
            painter.rounded_rectangle(box, radius=radius, fill=rgb(color) + (alpha,))
        else:
            painter.rectangle(box, fill=rgb(color) + (alpha,))
        frame = Image.alpha_composite(frame.convert("RGBA"), layer).convert("RGB")
        draw = ImageDraw.Draw(frame)

    for kind, *p in commands:
        if kind in ("rect", "round"):
            # Com escala fracionária (toque em 1024 × 600) uma borda de 1 px vira
            # 0,78 px: arredondar as bordas para o retângulo nunca ficar negativo.
            x, y, w, h = p[:4]
            if w <= 0 or h <= 0:
                continue
            x, y = round(x), round(y)
            box = (x, y, max(x, round(x + w) - 1), max(y, round(y + h) - 1))
        if kind == "rect":
            shape(box, p[4], 0, p[5] if len(p) > 5 else 255)
        elif kind == "round":
            shape(box, p[5], min(p[4], min(w, h) // 2), p[6] if len(p) > 6 else 255)
        elif kind == "image":
            sx, sy, w, h, x, y = map(int, p)
            crop = sheet.crop((sx, sy, sx + w, sy + h))
            key = Image.new("RGB", crop.size, rgb(data["key"]))
            mask = ImageChops.difference(crop, key).convert("L").point(lambda c: 255 if c else 0)
            frame.paste(crop, (x, y), mask)
        elif kind == "text":
            s, x, y, c, size, datum = p
            anchor = "lmr"[datum % 4] + "tmb"[datum // 4]
            draw.text((x, y), s, fill=rgb(c), font=ImageFont.truetype("DejaVuSans.ttf", size), anchor=anchor)
    if dest:
        frame.save(dest)
        print("C3D 2D:", dest)


def sound_effects(data, app):
    """Efeitos curtos do perfil ES5: WAV PCM 16 bits de ate 250 ms, sem loop, pitch
    ou barramento, viram sfxN.wav tocados por System.playWav depois do quadro. Os
    demais continuam mudos como antes, mas o build diz quais sao e por que."""
    from platforms.godot.bundle import sounds

    entries = {entry["id"]: entry for entry in data.get("sounds", {}).values()}
    files, clips, players, muted = {}, [], [], []

    def visit(node):
        sound = node.get("sound")
        if node.get("type") == "AudioStreamPlayer" and sound:
            entry = entries[sound["id"]]
            pcm = base64.b64decode(entry["pcm"]) if entry.get("pcm") else b""
            rate, channels = int(entry.get("rate", 0)), int(entry.get("channels", 0))
            reason = ""
            if not pcm:
                reason = "formato de áudio sem suporte"
            elif entry.get("loop"):
                reason = "loop"
            elif sound.get("pitch", 1.0) != 1.0 or sound.get("bus", 0):
                reason = "pitch ou barramento"
            elif not 8000 <= rate <= 48000 or channels not in (1, 2) or len(pcm) % (2 * channels):
                reason = "PCM 16 bits inválido"
            elif len(pcm) > rate * channels / 2:
                reason = "mais de 250 ms"
            if reason:
                muted.append(f"{node['path']}: {reason}")
            else:
                players.append(sound)
                clips.append(dict(path=node["path"], pcm=entry["pcm"], rate=rate, channels=channels,
                                  gain=10 ** (sound.get("volume", 0) / 20)))
        for child in node.get("children", []):
            visit(child)

    for root in [*data["scenes"].values(), *data.get("constructors", {}).values()]:
        visit(root)
    for line in muted:
        print(f"C3D AVISO: {line}. O nó fica mudo no perfil 2D ES5 da S31.")
    if muted:
        compat_report.note("\n".join(f"{line}. O nó fica mudo no perfil 2D ES5 da S31." for line in muted))
    if clips:
        for sound, name in zip(players, sounds(clips, app, files)):
            sound["file"] = name
        print(f"C3D: {len(clips)} efeitos de áudio curtos para a S31")


# Propriedades que o perfil ES5 resolve no atlas, na exportacao. Mudancas em
# em execucao nao redesenham: o script compila e o aviso diz o porque.
BAKED_PROPS = re.compile(
    r"\b(?:set_stretch_mode|stretch_mode|set_expand_mode|expand_mode|set_flip_[hv]|flip_[hv]|"
    r"set_tint_(?:under|progress|over)|tint_(?:under|progress|over)|nine_patch_stretch|"
    r"set_patch_margin|set_[hv]_axis_stretch_mode|axis_stretch_(?:horizontal|vertical)|patch_margin_\w+|draw_center|"
    r"set_texture|set_region_rect|region_rect|set_expand_mode)\b")


def baked_changes(data):
    return sorted({m for src in data["scripts"].values() for m in BAKED_PROPS.findall(src)})


def progress_fill(styles, under):
    """O estilo de preenchimento do ProgressBar, já opaco e achatado sobre o fundo da
    própria barra. No Godot ele sempre cobre esse fundo, então a cor é exata e
    dispensa System.setAlpha: direto no painel da S31 a mistura do CelerOS lê o
    pixel de trás com um readRect vazio (Panel_Device) e o preenchimento some."""
    bg, fill = styles[0]["bg"], styles[1]["bg"]

    def over(html, base):
        r, g, b, a = bytes.fromhex(html)
        t = a / 255
        return tuple(c * t + u * (1 - t) for c, u in zip((r, g, b), base))

    rgb = "".join(f"{round(c):02x}" for c in over(fill, over(bg, under)))
    return dict(styles[1], bg=rgb + "ff")


def build(data, args):
    native_app = getattr(args, "native_app", False) or os.environ.get("C3D_NATIVE_APP") == "1"
    if "C3D_TOUCH" in os.environ:
        data["touch"] = touch_controls(data, os.environ["C3D_TOUCH"], chords=True)
        data["bus"] = False
    name = "G" + re.sub("[^a-zA-Z0-9]", "", data["name"])[:23]
    if native_app:
        data["app1"] = True
        if data.get("bullet") and "C3D_APP_MAX_STEPS" in os.environ:
            steps = int(os.environ["C3D_APP_MAX_STEPS"])
            if not 1 <= steps <= 32:
                raise ValueError("C3D_APP_MAX_STEPS deve estar entre 1 e 32")
            data["clock"]["steps"] = steps
        name = "N" + name[1:]
    manifest = dict(
        name=name,
        packageName="local.c3d." + name.lower(),
        version="0.1.0",
        api=62,
        type="Game",
        category="Games",
        author="C3D",
        description="Dois dedos no centro para sair." if native_app or data.get("touch") else "Dois dedos para sair.",
        boards=["guition-s31"],
        requires=["psram"],
        permissions=["input"] if data.get("bus") else [],
        topbar=False,
    )
    report = f"{len(data['scenes'])} cenas, {len(data['scripts'])} scripts, {len(data['globals'])} autoloads"
    sources = ""
    if data.get("bullet"):
        data["box2d"] = bool(data.get("uses_2d"))
    engines = [e for e in ("box2d","bullet") if data.get(e)]
    if engines:
        data["engines"] = engines
    if engines or os.environ.get("C3D_PHYSICS_2D") == "native":
        data["native2d"] = True
        manifest["requires"].append("native")
    if native_app:
        manifest.update(main="main.clrn", api=70, permissions=[], requires=["psram", "native"])
        if data.get("box2d") or data.get("vehicles"):
            raise ValueError("APP1 ainda não suporta Box2D ou veículos")
    else:
        baked = baked_changes(data)
        sources = "\n".join(data["scripts"].values())
        code = script2d.compile_all(data)
        tree = (HERE / "tree2d.js").read_text().replace("// GENERATED", rules.RUNTIME + "\n" + code)
        if baked:
            message = ("O perfil 2D ES5 resolve " + ", ".join(baked)
                       + " na exportação. Mudanças em execução são guardadas, mas não redesenham.")
            print("C3D AVISO:", message)
            compat_report.note(message)
    output = ROOT / "build/godot"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        app = Path(tmp) / name
        app.mkdir()
        atlas(data, app, sources)
        if data.get("bullet") and not native_app:
            from platforms.godot import build as raster
            from platforms.godot.dynamics.lod import bake_palettes, fit, pack_shapes
            scene = data.pop("renderer")
            fit(scene, raster.world.TRIANGLES)
            bake_palettes(scene)
            data["shape_streams"] = pack_shapes(data["scenes"])
            if os.environ.get("C3D_PROFILE") == "1":
                data["profile"]=True
            if len(data["scenes"])>1 or any(c.get("script") for c in scene["cameras"]):
                scene["moving_camera"]=True
            data["mesh_visibility"]=len(scene["objects"])<=32 and bool(scene.get("moving_camera"))
            scene.update(name=name, game=True, canvas=(*data["atlas"],data["key"]))
            shutil.copyfile(HERE / "dynamics/canvas.h", app.parent / "canvas.h")
            (app.parent / "behaviors.inc").write_text(raster.package(scene, app))
            raster.compile_renderer(app, app.parent)
        for license_name in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
            source = Path(args.project) / license_name
            if source.is_file() and not source.is_symlink():
                (app / "license.json").write_text(
                    json.dumps({"license": source.read_text()}, ensure_ascii=False)
                )
                break
        (app / "app.json").write_text(json.dumps(manifest, indent=2))
        if not native_app:
            sound_effects(data, app)
        sdk = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS"))
        if native_app:
            preview_path = output / ("G" + name[1:] + ".png") if args.preview else None
            aot.compile_app(data, app, sdk, args, preview_path)
        else:
            (app / "tree.js").write_text(tree)
            shutil.copy2(HERE / "main2d.js", app / "main.js")
            shutil.copy2(HERE / "draw2d.js", app / "draw.js")
            if data.get("native2d"):
                if engines:
                    build_native.build(engines, app / "world.bin", vehicles=data.get("vehicles",False), deform=data.get("deform",False))
                    data["licenses"] = {e: (build_native.dependency(e) / build_native.DEPS[e][3]).read_text()
                                        for e in engines}
                else:
                    native2d.check_scene(data)
                    native2d.compile_core(app, sdk)
                data["world_sha256"] = hashlib.sha256((app / "world.bin").read_bytes()).hexdigest()
            (app / "scenes.js").write_text(compact_module(data))
        build_native.report_package(app)
        # O verificador so le o pacote temporario. Uma queda ou trava do Node
        # repete sem JIT; um erro de validacao nunca e repetido nem suprimido.
        lint = sdk / "tools/app_lint/lint.js"
        if lint.is_file():
            node([lint, app], timeout=30)
        if not native_app:
            preview(app, data, args.ms, output / (name + ".png") if args.preview else None)
        if engines:
            names = {"box2d": "Box2D", "bullet": "Bullet"}
            clock = data["clock"]
            print("C3D S31 OK ·", report)
            print("Física ·", " + ".join(names[e] for e in engines),
                  f"· {clock['ticks']} Hz · até {clock['steps']} passos por quadro")
        else:
            print("C3D 2D OK:", report)
        if args.s31_zip:
            archive(app, args.s31_zip, args.store_zip)
        elif args.deploy:
            board = device.Device(device.executable(sdk), args.deploy, name, manifest)
            print(board.check_storage())
            print(board.transfer(app, True))
        elif not args.check and not args.preview:
            dest = output / name
            if dest.is_symlink() or (
                dest.exists()
                and (
                    not dest.is_dir()
                    or any(
                        item.is_symlink() or not item.is_file() or not (app / item.name).is_file()
                        for item in dest.iterdir()
                    )
                )
            ):
                raise ValueError("Pasta de saída ocupada: " + str(dest))
            shutil.copytree(app, dest, dirs_exist_ok=True)
            print(dest)


def main():
    from platforms.godot import export_options

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("scene")
    parser.add_argument("--native-app", action="store_true")
    parser.add_argument("--gdnc")
    parser.add_argument("--godot", required=True)
    parser.add_argument("--ms", type=int, default=0)
    parser.add_argument("--store-zip", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--s31-zip")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--deploy")
    args = parser.parse_args()
    export_options.configure(os.environ, export_options.load(args.project))
    if args.gdnc:
        os.environ["GDNC"] = args.gdnc
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "canvas.json"
        proc = subprocess.run(
            [
                args.godot,
                "--headless",
                "--path",
                args.project,
                "-s",
                HERE / "scene2d.gd",
                "--",
                args.scene,
                path,
                *(["--native-app"] if args.native_app or os.environ.get("C3D_NATIVE_APP") == "1" else []),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=90,
        )
        if proc.returncode or "ERROR:" in proc.stdout or not path.is_file():
            raise ValueError(proc.stdout)
        build(json.loads(path.read_text()), args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        compat_report.failure(str(err))
        sys.exit(f"C3D: {err}")
