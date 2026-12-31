"""Bake the resolved Godot themes and proportional font masks for APP1."""

import base64
import io
import os
import struct

from PIL import Image, ImageChops, ImageFont

from .. import touch_art
from .spatial import packed


def paint(html):
    r, g, b, a = bytes.fromhex(html)
    return (round(a * 32 / 255) << 16) | (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def record(values):
    return "{" + ",".join(str(x) for x in values) + "}"


def progress_layer(layer, scale, raw):
    """Bake a TextureProgressBar layer without quantizing it to the 3D palette."""
    if not layer:
        return "{}"
    image = Image.open(io.BytesIO(base64.b64decode(layer["png"]))).convert("RGBA")
    w, h = [max(1, round(v * scale)) for v in image.size]
    if w > 65535:
        raise ValueError("APP1: textura de barra larga demais")
    tint = tuple(bytes.fromhex(layer["tint"]))
    image = ImageChops.multiply(image.resize((w, h)), Image.new("RGBA", (w, h), tint))
    if not image.getchannel("A").getbbox():
        return "{}"
    offset = len(raw)
    for r, g, b, a in struct.iter_unpack("4B", image.tobytes()):
        raw.extend(((g & 28) << 3 | b >> 3, (r & 248) | g >> 5, round(a * 32 / 255)))
    x, y = [round(v * scale) for v in layer["offset"]]
    return record([offset, x, y, w, h])


def pad_profile():
    """One quadrant, shared by every touch control. Only store the ring."""
    rows, coverage = [], []
    for y in range(42):
        row = []
        for x in range(42):
            # The two arcs are three pixels apart. In each pixel either
            # the rim meets the background or the center meets the rim.
            samples = [(16*x+i)**2 + (16*y+j)**2
                       for i in range(1, 16, 2) for j in range(1, 16, 2)]
            n = sum((d < (16*42)**2) + (d < (16*39)**2) for d in samples)
            row.append((n + 1) // 2)
        first, last = row.count(64), 42 - row.count(0)
        rows.append((first, last, len(coverage)))
        coverage.extend(row[first:last])
    return rows, coverage


def assets(project):
    data = project.data
    z = data.get("ui_scale", data["scale"])
    raw = bytearray()
    masks = {}

    def mask(image):
        pixels = bytes((v + 8) // 17 for v in image.tobytes())
        if pixels not in masks:
            masks[pixels] = len(raw)
            raw.extend(
                lo | (hi << 4) for lo, hi in zip(pixels[::2], (pixels + b"\0")[1::2])
            )
        return masks[pixels]

    def scaled(v):
        return round(v * z)

    def extent(v):
        return max(1, scaled(v)) if v > 0 else 0

    def style(info):
        if not info:
            return "{}"
        return record(
            [
                paint(info["bg"]),
                paint(info.get("border", "00000000")),
                record(map(extent, info.get("widths", []))),
                record(map(extent, info.get("radii", []))),
                int(info.get("aa", False)),
            ]
        )

    styles = [("{}", "{}", "{}")]
    widgets = ["{}"]
    bars = ["{}"]
    margins = ["{}"]
    faces = ["{}"]
    spacing = any("font_spacing" in n for n in project.defs)
    glyphs = []
    keys = {}
    fonts = {}
    outlines = {}
    outline_masks = []
    # Include characters authored by scripts and labels alongside printable ASCII.
    text = "".join(n.get("text", "") for n in project.defs) + "".join(
        data["scripts"].values()
    )
    charset = sorted(
        set(range(32, 127)) | {ord(c) for c in text + text.upper() if ord(c) > 126}
    )
    if len(charset) > 65536:
        raise ValueError("APP1 suporta até 65536 glifos por fonte")
    indices = {chr(cp): i for i, cp in enumerate(charset)}

    def face(n):
        if "ui_font" not in n or (
            n["type"] == "Button" and not n.get("text") and n.get("image", -1) >= 0
        ):
            return 0
        size = max(13, scaled(n["font_size"]))
        if "label3" in n:
            # Physical size is independent of viewport stretch.
            size = min(48, max(13, n["font_size"]))
        # Preserve fractional advances when a scaled label wraps. Rounding
        # the font size first can move several words onto a different line.
        em = max(13.0, n["font_size"] * z) if n.get("autowrap_mode") else size
        # Godot applies spacing_space instead of spacing_glyph when nonzero.
        gap, space = n.get("font_spacing", (0, 0))
        space = round((space or gap) * z * 16)
        gap = round(gap * z * 16)
        key = (n["ui_font"], size, em, gap, space)
        if key in keys:
            return keys[key]
        font_bytes = base64.b64decode(data["ui_fonts"][key[0]])
        try:
            font = ImageFont.truetype(io.BytesIO(font_bytes), size)
        except OSError:
            print("APP1: formato de fonte incompatível, usando DejaVu Sans", n["path"])
            font = ImageFont.truetype("DejaVuSans.ttf", size)
        keys[key] = len(faces)
        fonts[len(faces)] = font
        metrics = [len(glyphs), len(charset), sum(font.getmetrics())]
        if spacing:
            metrics.extend((gap, space))
        faces.append(record(metrics))
        for cp in charset:
            ch = chr(cp)
            bitmap, (x, y) = font.getmask2(ch, mode="L")
            w, h = bitmap.size
            image = Image.frombytes("L", (w, h), bytes(bitmap)) if w * h else None
            glyphs.append(
                record(
                    [
                        cp,
                        mask(image) if image else 0,
                        w,
                        h,
                        x,
                        y,
                        round(font.getlength(ch) * 16 * em / size) + (space if ch == " " else gap),
                        indices.get(ch.upper(), indices[ch]),
                    ]
                )
            )
        return keys[key]

    def bake_outline(face_id, radius):
        # Rotating a wide stroke as dozens of offset glyphs makes a single
        # label more expensive than the 3D frame. Keep color out of the mask
        # so AnimationPlayer can tint it without rebuilding the atlas.
        key = (face_id, radius)
        if not face_id or not radius or not project.label_rotation or key in outlines:
            return
        outlines[key] = len(outline_masks)
        for cp in charset:
            bitmap, (x, y) = fonts[face_id].getmask2(chr(cp), mode="L", stroke_width=radius)
            w, h = bitmap.size
            offset = mask(Image.frombytes("L", (w, h), bytes(bitmap))) if w and h else 0
            outline_masks.append(record([offset, w, h, x, y]))

    def style_id(info):
        size, sx, sy, color, center = (info or {}).get("shade", (0, 0, 0, "00000000", False))
        shade = "{}"
        if size > 0 and paint(color) >> 16:
            shade = record([extent(size), scaled(sx), scaled(sy), paint(color), int(center)])
        expand = [scaled(v) for v in (info or {}).get("expand", ())]
        code = (style(info), shade, record(expand) if any(expand) else "{}")
        if code not in styles:
            styles.append(code)
        return styles.index(code)

    scrolls = ["{}"]
    scroll_ids = [0]
    sliders = ["{}"]
    slider_ids = [0]
    for n in project.defs:
        ink = n.get("ink", "ffffffff")
        inks = n.get("inks", [ink] * 3)
        boxes = [style_id(info) for info in n.get("styles", [])]
        pair = n.get("scroll_bars")
        if pair:
            entry = record(
                record([bar["thickness"], *(style_id(bar[k]) for k in ("track", "grip", "down"))])
                for bar in pair
            )
            if entry not in scrolls:
                scrolls.append(entry)
            scroll_ids.append(scrolls.index(entry))
        else:
            scroll_ids.append(0)
        slider = n.get("slider")
        if slider:
            # Slider do Godot: trilho e área com a altura mínima do estilo, mais o
            # grabber normal, destacado e desabilitado.
            entry = record(
                [
                    *(style_id(slider[k]) for k in ("track", "area", "area_hi")),
                    max(1, scaled(slider["track_size"][1])),
                    max(1, scaled(slider["area_size"][1])),
                    record(slider["grabber"]),
                ]
            )
            if entry not in sliders:
                sliders.append(entry)
            slider_ids.append(sliders.index(entry))
        else:
            slider_ids.append(0)
        boxes = (boxes * 3)[:3] if boxes else [0] * 3
        outline, stroke = n.get("outline", [0, "00000000"])
        dx, dy, shade = n.get("shadow", [0, 0, "00000000"])
        bar = 0
        if "progress_layers" in n:
            bar = len(bars)
            p = n.get("progress_margins")
            margins.append(record(map(scaled, p)) if p is not None else "{-1}")
            bars.append(record(progress_layer(layer, z, raw) for layer in n["progress_layers"]))
        face_id = face(n)
        bake_outline(face_id, min(extent(outline), 4))
        widgets.append(
            record(
                [
                    face_id,
                    record(boxes),
                    record(map(paint, inks)),
                    min(extent(outline), 4),
                    paint(stroke),
                    scaled(dx),
                    scaled(dy),
                    paint(shade),
                    n.get("texture_pressed", -1),
                    n.get("texture_disabled", -1),
                    *([bar] if project.texture_progress else []),
                ]
            )
        )
    pads = []
    for name, x, y, w, h, label in touch_art.layout(
        data.get("touch", []), project.spatial
    ):
        mark = mask(touch_art.symbol(name, label))
        accent = paint(
            "77edceff"
            if "+" in name
            else "ffce76ff"
            if name in ("launch", "jump")
            else "ffffffff"
        )
        pads.append(record([x, y, w, h, mark, accent]))
    layers = []
    if data.get("atlas_alpha"):
        offsets = {}
        layers = ["{}"] * len(data["images"])
        for index, (*rect, pixels) in data["atlas_alpha"].items():
            if pixels not in offsets:
                offsets[pixels] = len(raw)
                raw.extend(pixels)
            layers[index] = record([offsets[pixels], *rect])
    codes = [packed("uiMasks", bytes(raw or b"\0"), data.get("app_deflate", False),
                    data.get("sd_store"), embed_overflow=True), "uint8_t coverage[uiMasksBytes];"]
    if outlines:
        codes += [
            "#define WITH_OUTLINE_MASKS 1",
            "struct StrokeMask { int offset; short w,h,x,y; };",
            "const StrokeMask strokes[]=" + record(outline_masks) + ";",
            "struct StrokeSet { int face, radius, first; };",
            "const StrokeSet strokeSets[]=" + record(record([*key, pos]) for key, pos in outlines.items()) + ";",
        ]
    if any(n.get("button_group_id") for n in project.defs):
        groups = [0] + [n.get("button_group_id", 0) for n in project.defs]
        codes += ["#define WITH_BUTTON_GROUPS 1", "const int16_t buttonGroup[]=" + record(groups) + ";"]
    if any(n["type"] == "CheckBox" for n in project.defs):
        checked = [-1] + [n.get("texture_hover_pressed", -1) for n in project.defs]
        codes += ["#define WITH_CHECKBOX 1", "const int checkedDisabled[]=" + record(checked) + ";"]
    if any("button_icon" in n for n in project.defs):
        icons = ["{}"]
        icon_ids = [0]
        for n in project.defs:
            icon = n.get("button_icon")
            entry = "{}"
            if icon:
                entry = record([
                    record(map(scaled, icon["margins"])),
                    record(f"{c}u" for c in icon["colors"]),
                    icon["x"], icon["y"], scaled(icon["gap"]),
                    extent(icon["max_width"]), int(icon["expand"]),
                ])
            if entry not in icons:
                icons.append(entry)
            icon_ids.append(icons.index(entry))
        codes += [
            "#define WITH_BUTTON_ICONS 1",
            "struct ButtonIcon { int margin[4]; uint32_t color[3]; int x,y,gap,limit,expand; };",
            "const ButtonIcon buttonIcons[]=" + record(icons) + ";",
            "const uint16_t buttonIconIndex[]=" + record(icon_ids) + ";",
        ]
    def overlay(n):
        limits = n.get("overlay_range", (0, 0, 0, 0))
        return record([int(n.get("overlay_depth", False)), *(f"{float(v)}f" for v in limits)])

    if getattr(project, "labels3", False) or getattr(project, "billboards", False):
        codes.append("struct Overlay { bool depth; float begin, end, nearMargin, farMargin; };")
    if getattr(project, "billboards", False):
        textures, sprites, index = {}, {}, [0]
        for n in project.defs:
            if "billboard3" not in n:
                index.append(0)
                continue
            q = n["billboard3"]
            texture = tuple(paint(f"{int(c):08x}") for c in q["pixels"])
            tile = textures.setdefault(texture, len(textures))
            style = record([overlay(n), tile, int(q["add"]),
                            *(f"{float(q[k])}f" for k in ("width", "height", "fade"))])
            index.append(sprites.setdefault(style, len(sprites) + 1))
        scale = int(os.environ.get("C3D_APP_SCALE", "2"))
        codes += [
            f"#define BILLBOARD_SCALE {scale if scale in (4,8) else 1}",
            "struct Billboard { Overlay overlay; int tile; bool add; float w, h, fade; };",
            "constexpr uint16_t billboardIndex[]=" + record(index) + ";",
            "constexpr Billboard billboards[]=" + record(sprites) + ";",
            "constexpr unsigned billboardTex[][256]=" + record(record(t) for t in textures) + ";",
        ]
    if getattr(project, "labels3", False):
        labels = []
        for index, n in enumerate(project.defs, 1):
            if "label3" in n:
                pixel, x, y, both, billboard, fixed, linear = n["label3"]
                factor = n["font_size"] / min(48, max(13, n["font_size"]))
                labels.append(record([index, int(both), int(billboard), int(fixed), int(linear),
                                      f"{pixel * factor}f", f"{x / factor}f", f"{y / factor}f", overlay(n)]))
        codes += [
            "struct WorldText { int def; bool both, billboard, fixed, linear; float pitch, x, y; Overlay overlay; };",
            "const WorldText labels3[]=" + record(labels) + ";",
        ]
    if project.texture_rects and any(n.get("linear_filter") for n in project.defs):
        filters = [0, *(int(n.get("linear_filter", False)) for n in project.defs)]
        codes += [
            "#define WITH_LINEAR_RECTS 1",
            "const uint8_t linearRects[]=" + record(filters) + ";",
        ]
    if pads:
        arcs, samples = pad_profile()
        codes += [
            "#define WITH_PAD_ARCS 1",
            "struct PadArc { uint8_t start, end; uint16_t offset; };",
            "const PadArc padArcs[]=" + record(map(record, arcs)) + ";",
            "const uint8_t padWeights[]=" + record(samples) + ";",
        ]
    if layers:
        codes += [
            "#define WITH_ATLAS_ALPHA 1",
            "struct AlphaMask { int offset; short x, y, w, h, dx, dy; };",
            "const AlphaMask textureMasks[]=" + record(layers) + ";",
        ]
    if len(scrolls) > 1:
        codes += [
            "struct ScrollSkin { int thickness, track, grip, down; };",
            "const ScrollSkin scrollSkins[][2]=" + record(scrolls) + ";",
            "const uint16_t scrollSkinIndex[]=" + record(scroll_ids) + ";",
        ]
    if len(sliders) > 1:
        codes += [
            "struct SliderSkin { int track, area, lit; short trackH, areaH; int grabber[3]; };",
            "const SliderSkin sliderSkins[]=" + record(sliders) + ";",
            "const uint16_t sliderIndex[]=" + record(slider_ids) + ";",
        ]
    if project.flow or any(n.get("line_height") for n in project.defs):
        flow = ["{}"]
        for n in project.defs:
            flow.append(record([n.get("line_height", 0), round(n.get("line_gap", 0)), n.get("wrap_trim", 192)]))
        codes += [
            "#define WITH_LINE_METRICS 1",
            "struct LineMetrics { short height, gap, trim; };",
            "const LineMetrics lineMetrics[]=" + record(flow) + ";",
        ]
    if any(n.get("shadow") for n in project.defs):
        codes.append("#define WITH_TEXT_SHADOWS 1")
    if any(expand != "{}" for _, _, expand in styles):
        codes += [
            "#define WITH_STYLE_EXPANSION 1",
            "const int styleExpansion[][4]=" + record(expand for _, _, expand in styles) + ";",
        ]
    if any(shade != "{}" for _, shade, _ in styles):
        codes += [
            "#define WITH_STYLE_SHADOWS 1",
            "struct StyleShadow { int size, x, y, color, center; };",
            "const StyleShadow shades[]=" + record(shade for _, shade, _ in styles) + ";",
        ]
    styles = [box for box, _, _ in styles]
    if len(bars) > 1:
        codes += [
            "const int progressMargins[][4]=" + record(margins) + ";",
            "struct ProgressLayer { int offset, x, y, w, h; };",
            "const ProgressLayer progressBars[][3]=" + record(bars) + ";",
        ]
    unique = list(dict.fromkeys(widgets))
    codes.append(
        "const uint16_t widgetIndex[]=" + record(unique.index(w) for w in widgets) + ";"
    )
    for ty, name, items in [
        ("Widget", "widgets", unique),
        ("Style", "styles", styles),
        ("Face", "faces", faces),
        ("Glyph", "glyphs", glyphs),
        ("Pad", "pads", pads + ["{}"]),
    ]:
        codes.append(f"const {ty} {name}[]=" + record(items or ["{}"]) + ";")
    if project.layout:
        # Deduplicate static metrics. The runtime recomputes the minimum
        # for containers from their visible children.
        metrics = ["{}"]
        indices = [0]
        for n in project.defs:
            if "minimum" not in n:
                indices.append(0)
                continue
            gaps = n.get("grid_gap", [n.get("gap", 0)] * 2)
            item = record(
                [
                    record(map(round, n["minimum"])),
                    record(gaps),
                    record(n.get("insets", [])),
                    n.get("box_align", 0),
                    project.prototypes.strings.get(n.get("text"), 0),
                    int(n.get("clip_contents", False)),
                    record(n.get("scroll_axes", [])),
                ]
            )
            if item not in metrics:
                metrics.append(item)
            indices.append(metrics.index(item))
        codes += [
            "struct Metrics { int min[2], gap[2], pad[4], alignment, caption, clip, scroll[2]; };",
            "const Metrics metrics[]=" + record(metrics) + ";",
            "const uint16_t metricIndex[]=" + record(indices) + ";",
        ]
    return "\n".join(codes)
