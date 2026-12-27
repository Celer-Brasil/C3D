"""Generate a pair of articulated signal towers without external assets."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from modelkit import Mesh, GLOW, write_pack


def tower(accent):
    model = Mesh([("base", None, (0, 0, 0)), ("rotor", "base", (0, 0, 1.25))])
    model.loft("base", [(z, 0, 0, r, r) for z, r in
                        [(0, .45), (.15, .45), (.22, .32), (.78, .23),
                         (.94, .22), (1.04, .33), (1.12, .33)]],
               [0x233553, accent, 0xE4EDF9, accent, 0x385571, 0x233553], sides=12)
    model.box("base", (.25, -.09, .18), (.32, .09, .49), 0x213451)
    model.loft("rotor", [(-.13, 0, 0, .18, .18), (.13, 0, 0, .18, .18)],
               [accent], flags=GLOW)
    model.loft("rotor", [(.13, 0, 0, .29, .29), (.33, 0, 0, .04, .04)], [accent])
    model.box("rotor", (-.28, -.04, -.11), (.28, .04, .12), 0x203954)
    model.clip("spin", 2, lambda t: ({"rotor": (0, 0, 360*t)}, (0, 0, 0)))
    return model


def generate(folder):
    folder.mkdir(parents=True, exist_ok=True)
    index = write_pack(folder / "models.bin", {"amber": tower(0xFF7825), "ice": tower(0x15EAD6)})
    (folder / "models.js").write_text("module.exports=" + json.dumps({"meshes": index, "rooms": {}}) + ";\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
