"""Check the same triangle through all supported glTF containers."""
import base64
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gltf import load_mesh
from modelkit import write_pack


class ImportTest(unittest.TestCase):
    def test_triangle(self):
        raw = struct.pack("<3fI3fI3fI", 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0)
        doc = dict(asset={"version": "2.0"}, nodes=[dict(mesh=0)],
                   meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])],
                   accessors=[dict(bufferView=0, count=3, componentType=5126, type="VEC3")],
                   bufferViews=[dict(buffer=0, byteLength=48, byteStride=16)],
                   buffers=[dict(byteLength=len(raw), uri="tri.bin")])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            text, glb, pack = root / "tri.gltf", root / "tri.glb", root / "models.bin"
            (root / "tri.bin").write_bytes(raw)
            text.write_text(json.dumps(doc))
            mesh = load_mesh(text)
            self.assertEqual(list(mesh.verts[2][0]), [0, 0, 1])
            write_pack(pack, {"tri": mesh})
            expected = pack.read_bytes()
            doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(raw).decode()
            text.write_text(json.dumps(doc))
            write_pack(pack, {"tri": load_mesh(text)})
            self.assertEqual(pack.read_bytes(), expected)
            del doc["buffers"][0]["uri"]
            info = json.dumps(doc).encode()
            info += b" " * (-len(info) % 4)
            header = struct.pack("<4sIII4s", b"glTF", 2, 28 + len(info) + len(raw), len(info), b"JSON")
            glb.write_bytes(header + info + struct.pack("<I4s", len(raw), b"BIN\0") + raw)
            write_pack(pack, {"tri": load_mesh(glb)})
            self.assertEqual(pack.read_bytes(), expected)
            glb.write_bytes(glb.read_bytes()[:-4])
            with self.assertRaises(ValueError):
                load_mesh(glb)


if __name__ == "__main__":
    unittest.main()
