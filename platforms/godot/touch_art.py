"""Shared touch layout and supersampled action symbols for APP1 and Android."""

from PIL import Image, ImageDraw, ImageFont

SIZE = 88
DIRECTIONS = {"left": 90, "right": -90, "forward": 0, "up": 0, "down": 180, "back": 180}


def layout(buttons, spatial=True):
    """Preserve two side columns unless the scene has a full movement pad."""
    names = {name for name, *_ in buttons}
    four = spatial and {"move_left", "move_right", "move_forward", "move_back"} <= names
    cluster = {
        "move_left": (64, 444),
        "move_right": (248, 444),
        "move_forward": (156, 352),
        "move_back": (156, 536),
    }
    extra = [
        name
        for name, *_ in buttons
        if name not in cluster and not name.startswith("reset_")
    ]
    four = four and len(extra) <= 3 and sum(n.startswith("reset_") for n in names) <= 1
    # A scene-owned stick leaves just a chord and reset in the corners.
    corners = spatial and len(names) == 2 and len(extra) == 1 and "+" in extra[0] and any(
        n.startswith("reset_") for n in names
    )
    for name, side, y, h, label in buttons:
        x, cy = (968 if side else 56), y + h // 2
        if four or corners:
            if name in cluster:
                x, cy = cluster[name]
            elif name.startswith("reset_"):
                x, cy = 960, 64
            else:
                x, cy = [(952, 504), (850, 444), (950, 370)][extra.index(name)]
        yield name, x, cy, 46 if four or corners else 56, 46 if four or corners else h // 2, label


def symbol(name, label):
    """Draw icons at 4x, then reduce to an 8-bit coverage mask."""
    im = Image.new("L", (192, 192))
    d = ImageDraw.Draw(im)

    def line(points, width=5):
        xy = [(x * 4, y * 4) for x, y in points]
        d.line(xy, fill=255, width=width * 4, joint="curve")
        for x, y in xy:
            r = width * 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)

    key = name.split("_")[-1]
    if "+" not in name and key in DIRECTIONS and not name.startswith("turn_"):
        line([(10, 25), (24, 11), (38, 25)], 6)
        line([(24, 12), (24, 38)], 6)
        im = im.rotate(DIRECTIONS[key])
    elif name.startswith(("reset", "restart", "turn_")):
        d.arc((25, 25, 167, 167), 195, 507, fill=255, width=19)
        line([(7, 7), (7, 21), (20, 21)], 4)
        if key == "right":
            im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif key in ("shoot", "fire") and "+" not in name:
        d.ellipse((32, 32, 160, 160), outline=255, width=15)
        d.ellipse((82, 82, 110, 110), fill=255)
        for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            line([(24 + x * 13, 24 + y * 13), (24 + x * 21, 24 + y * 21)], 4)
    elif key == "camera":
        d.rounded_rectangle((19, 54, 173, 157), radius=17, outline=255, width=15)
        d.ellipse((67, 74, 126, 133), outline=255, width=13)
        line([(16, 13), (19, 9), (29, 9), (32, 13)], 4)
    elif key == "headlights":
        d.arc((24, 31, 114, 161), -90, 90, fill=255, width=16)
        line([(17, 10), (17, 38)], 4)
        for y in (15, 24, 33):
            line([(32, y), (42, y-3)], 3)
    elif name in ("accelerate", "reverse"):
        sign = -1 if name == "accelerate" else 1
        for y in (17, 31):
            line([(10, y - sign * 6), (24, y + sign * 6), (38, y - sign * 6)])
    elif "jump" in name or name == "launch":
        line([(11, 23), (24, 10), (37, 23)])
        if "+" in name:
            line([(11, 38), (24, 25), (37, 38)])
        else:
            line([(24, 12), (24, 29)])
            line([(12, 38), (36, 38)], 4)
    else:
        words = label.replace("+", " + ").split()
        if max(map(len, words), default=0) > 6:
            words = [label[:5], label[5:]]
        caption = "\n".join(words)
        for size in range(62, 13, -2):
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", size)
            box = d.multiline_textbbox((0, 0), caption, font=font)
            if box[2] - box[0] < 190 and box[3] - box[1] < 168:
                break
        d.multiline_text(
            (96 - (box[2] + box[0]) / 2, 96 - (box[3] + box[1]) / 2),
            caption,
            font=font,
            fill=255,
            align="center",
        )
    return im.resize((48, 48), Image.Resampling.LANCZOS)


def texture(name, label, down):
    """Rasterize the same two touch states for Godot's TouchScreenButton."""
    tint = (
        "#77edce"
        if "+" in name
        else "#ffce76"
        if name in ("launch", "jump")
        else "#ffffff"
    )
    ink = "#081c29"
    size = SIZE + 8
    im = Image.new("RGBA", (size * 3, size * 3))
    d = ImageDraw.Draw(im)
    y = 6 if down else 0
    d.ellipse((18, 27 + y, 270, 279 + y), fill="#00000040")
    d.ellipse(
        (18, 18 + y, 270, 270 + y),
        fill=tint if down else ink + "c0",
        outline="#ffffff" if down else tint + "bc",
        width=9,
    )
    im = im.resize((size, size), Image.Resampling.LANCZOS)
    icon = Image.new("RGBA", (48, 48), ink if down else tint)
    icon.putalpha(symbol(name, label))
    im.alpha_composite(icon, (24, 24 + y // 3))
    return im


def stick_textures():
    """A stationary compass ring and a movable cap for two TextureRects."""
    base = Image.new("RGBA", (600, 600))
    draw = ImageDraw.Draw(base)
    draw.ellipse((9, 9, 590, 590), fill="#081c2988", outline="#77edceb8", width=9)
    for angle in range(0, 360, 90):
        draw.arc((25, 25, 574, 574), angle - 9, angle + 9, fill="#77edce", width=9)
        draw.line([(259, 95), (300, 59), (341, 95)], fill="#bfffee", width=15, joint="curve")
        base = base.transpose(Image.Transpose.ROTATE_90)
        draw = ImageDraw.Draw(base)
    cap = Image.new("RGBA", (300, 300))
    draw = ImageDraw.Draw(cap)
    draw.ellipse((14, 23, 285, 294), fill="#00000040")
    draw.ellipse((14, 14, 285, 285), fill="#0c2d3cfa", outline="#77edce", width=10)
    draw.ellipse((105, 105, 194, 194), fill="#77edce")
    return (base.resize((200, 200), Image.Resampling.LANCZOS),
            cap.resize((100, 100), Image.Resampling.LANCZOS))


def android(work, sides):
    if __package__:
        from .build2d import touch_controls
    else:
        from build2d import touch_controls
    spec = ":".join(",".join(group) for group in sides)
    actions = {action for group in sides for action in group}
    buttons = touch_controls(dict(actions=actions), spec, chords=True)
    centers = []
    for i, (name, x, y, w, h, label) in enumerate(layout(buttons)):
        for pressed in (0, 1):
            with (work / f"c3d_touch_{i}_{pressed}.png").open("xb") as f:
                texture(name, label, pressed).save(f, "PNG")
        centers.append([x, y])
    return centers
