"""Generate a pair of articulated signal towers without external assets."""
import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from modelkit import Mesh, GLOW, texture565, write_pack


def masonry():
    """A mesma faixa de alvenaria atende aos quatro farois."""
    image = Image.new("RGB", (64, 64), "#a5b1bf")
    draw = ImageDraw.Draw(image)
    bricks = ["#edf2fa", "#faf6e8", "#dce6ef", "#fffdf1", "#e9edf1"]
    for row in range(8):
        y = row*8
        for x in range(-8*(row % 2), 64, 16):
            draw.rectangle((x, y, x+14, y+6), fill=bricks[(x//16 + row*3) % len(bricks)])
    for x in (16, 48):
        for radius, color in [(9, "#233653"), (7, "#e3a450"), (5, "#182e48")]:
            draw.ellipse((x-radius, 20-radius, x+radius, 20+radius), fill=color)
        draw.line((x-3, 20, x, 17), fill="#94deee", width=2)
    draw.rectangle((0, 55, 63, 63), fill="#34516c")
    draw.line((0, 56, 63, 56), fill="#efb858", width=2)
    return texture565(image, repeat=(True, False), mipmaps=3)


def tower(accent, wall, compact=False, distant=False):
    model = Mesh([("base", None, (0, 0, 0)), ("rotor", "base", (0, 0, 1.25))])
    sides = 6 if distant else 8 if compact else 12
    model.loft("base", [(z, 0, 0, r, r) for z, r in
                        [(0, .45), (.15, .45), (.22, .32)]],
               [0x233553, accent], sides=sides, cap=(not compact, False))
    # Duplicar a costura para que U possa chegar a 3 voltas sem voltar a 0.
    points, uv = [], []
    for z, r, v in [(.22, .32, 1), (.78, .23, 0)]:
        for i in range(sides+1):
            angle = (i+.5)*2*math.pi/sides
            points.append((r*math.cos(angle), r*math.sin(angle), z))
            uv.append((3*i/sides, v))
    model.add("base", points, [((i,i+1,i+sides+2,i+sides+1), 0xffffff) for i in range(sides)],
              uv=uv, texture=wall)
    rings = [(.78, .23), (1.04, .33), (1.12, .33)]
    colors = [accent, 0x233553]
    if not compact:
        rings.insert(1, (.94, .22))
        colors.insert(1, 0x385571)
    model.loft("base", [(z, 0, 0, r, r) for z, r in rings],
               colors, sides=sides, cap=(False, True))
    if not distant:
        model.box("base", (.25, -.09, .18), (.32, .09, .49), 0x213451)
    facets = 5 if distant else 8
    model.loft("rotor", [(-.13, 0, 0, .18, .18), (.13, 0, 0, .18, .18)],
               [accent], sides=facets, flags=GLOW, cap=(not compact, not compact))
    model.loft("rotor", [(.13, 0, 0, .29, .29), (.33, 0, 0, .04, .04)], [accent],
               sides=facets, cap=(not distant, True))
    model.box("rotor", (-.28, -.04, -.11), (.28, .04, .12), 0x203954)
    if not distant:
        model.clip("spin", 2, lambda t: ({"rotor": (0, 0, 360*t)}, (0, 0, 0)))
    return model


def sea(compact=False):
    # Concentrar vertices perto dos farois. Uma metade por nucleo com a
    # fileira central duplicada para manter os dois lotes independentes.
    model = Mesh([("surface", None, (0, 0, 0))])
    axis = [i/5 for i in range(1, 12)] + [2.6, 3.3, 4.5, 7, 12, 63]
    if compact:
        axis = [0.65, 1.34, 1.92, 2.7, 8.0]
    xs = [-x for x in reversed(axis)] + [0] + axis
    n = len(xs)
    for ys in (xs[:n//2+1], xs[n//2:]):
        points = [(x/4, y/4, 0) for y in ys for x in xs]
        model.add("surface", points, [((i, i+1, i+1+n, i+n), 0x09698a, GLOW)
                  for i in range(len(points)-n) if i % n != n-1])
    return model


def reflection(accent):
    # A captura reduzida precisa da silhueta e das faixas de cor.
    model = Mesh([("base", None, (0, 0, 0))])
    model.loft("base", [(z, 0, 0, r, r) for z, r in
                        [(0, .46), (.22, .34), (.85, .25), (1.1, .33), (1.58, .12)]],
               [accent, 0xc2d8da, 0x354362, accent], sides=4, spin=0, cap=(False, False), flags=GLOW)
    return model


def generate(folder, compact=False, app1=False):
    folder.mkdir(parents=True, exist_ok=True)
    wall = masonry()
    models = {"amber": tower(0xFF7825, wall, compact), "ice": tower(0x15EAD6, wall, compact),
              "sea": sea(compact)}
    if compact:
        models.update(amberLow=reflection(0xff852a), iceLow=reflection(0x15ead6))
        models.update(amberFar=tower(0xFF7825, wall, compact, distant=True),
                      iceFar=tower(0x15EAD6, wall, compact, distant=True))
    index = write_pack(folder / "models.bin", models)
    if app1:
        data = (folder / "models.bin").read_bytes()
        (folder / "orbit_models.inc").write_text(
            "static constexpr uint8_t models[]={" + ",".join(map(str, data)) + "};\n")
        return
    (folder / "models.js").write_text("module.exports=" + json.dumps({"meshes": index, "rooms": {}}) + ";\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), "--compact" in sys.argv[2:], "--app1" in sys.argv[2:])
