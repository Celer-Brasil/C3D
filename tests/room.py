"""A synthetic depth discontinuity hides the left half of the beacon."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from packroom import pack_room

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    view = dict(name="front", eye=[0, -3, .8], right=[1, 0, 0], up=[0, 0, 1],
                fwd=[0, 1, 0], focal=.9, zone=[])
    (folder / "room.json").write_text(json.dumps({"views": [view]}))
    size = (160, 120)
    Image.new("RGB", size, (0, 0, 0)).save(folder / "0.png")
    depth = np.full((120, 160), 10.0)
    depth[:, :80] = 1
    np.save(folder / "0.npy", depth)
    room = folder / "fixture.bin"
    pack_room(folder, room, size)
    subprocess.run([sys.argv[1], sys.argv[2], room], check=True)
