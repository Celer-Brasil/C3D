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
from modelkit import Mesh, write_pack


class ImportTest(unittest.TestCase):
    def test_chain_radius(self):
        model = Mesh([("root", None, (2, 0, 0))] + [
            (str(i), str(i-1) if i else "root", (0, 1, 0)) for i in range(5)])
        model.add("4", [(0, 0, 0), (0, 1, 0), (1, 0, 0)], [((0, 1, 2), 0xffffff)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"chain.bin"
            write_pack(path, {"chain": model})
            radius, = struct.unpack_from("<f", path.read_bytes(), 8+40)
            self.assertGreaterEqual(radius, 6)
            self.assertLess(radius, 6.01)

    def test_animation(self):
        # A ordem dos joints difere da arvore. Bind do pai gira +90 em Y.
        # A rotacao local X do filho vira Y no C3D, passando por 90 graus.
        data, views, accessors = bytearray(), [], []

        def add(kind, rows, code="f"):
            raw = struct.pack("<" + code * sum(map(len, rows)), *(n for row in rows for n in row))
            views.append(dict(buffer=0, byteOffset=len(data), byteLength=len(raw)))
            data.extend(raw)
            accessors.append(dict(bufferView=len(views)-1, count=len(rows), type=kind,
                                  componentType=5126 if code == "f" else 5121))
            return len(views)-1

        pos = add("VEC3", [(0,2,0), (1,2,0), (0,3,0)])
        joints = add("VEC4", [(0,0,0,0)]*3, "B")
        weights = add("VEC4", [(1,0,0,0)]*3)
        bind = add("MAT4", [(0,0,1,0, 0,1,0,0, -1,0,0,0, 0,-y,0,1) for y in [2,1]])
        times = add("SCALAR", [(0,), (1,)])
        move = add("VEC3", [(0,1,0), (1,2,3)])
        spin = add("VEC4", [(0,0,0,1), (-3**.5/2,0,0,-.5)])
        attrs = dict(POSITION=pos, JOINTS_0=joints, WEIGHTS_0=weights)
        animation = dict(name="turn", samplers=[dict(input=times, output=v) for v in (move, spin)],
                         channels=[dict(sampler=0, target=dict(node=2, path="translation")),
                                   dict(sampler=1, target=dict(node=1, path="rotation"))])
        doc = dict(asset=dict(version="2.0"), nodes=[dict(mesh=0,skin=0), dict(name="tip",translation=[0,1,0]),
                   dict(name="base",children=[1],translation=[0,1,0], rotation=[0,.5**.5,0,.5**.5])],
                   meshes=[dict(primitives=[dict(attributes=attrs)])], skins=[dict(joints=[1,2],inverseBindMatrices=bind)],
                   accessors=accessors, bufferViews=views, animations=[animation],
                   buffers=[dict(byteLength=len(data),uri="actor.bin")])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"actor.gltf"
            path.with_suffix(".bin").write_bytes(data)
            path.write_text(json.dumps(doc))
            self.assertFalse(load_mesh(path).clips)
            mesh = load_mesh(path, animation_fps=4)
            self.assertEqual(mesh.names, ["base", "tip"])
            rows = mesh.clips[0][3]
            self.assertEqual(len(rows), 5)
            self.assertEqual(rows[2], [1024,-3072,1024,0,0,0,0,10923,0])
            self.assertEqual(rows[3][-3:], [0,16384,0])
            self.assertEqual(rows[4][-3:], [0,21845,0])
            index = write_pack(Path(tmp)/"models.bin", {"actor":mesh})
            self.assertEqual(index["actor"]["clips"]["turn"], dict(id=0,ms=1000,loop=False))
            for bad in (0, 121, 3.5):
                with self.assertRaises(ValueError):
                    load_mesh(path, animation_fps=bad)
            for interpolation, error in (("STEP","LINEAR"), ("CUBICSPLINE","valores")):
                animation["samplers"][0]["interpolation"] = interpolation
                path.write_text(json.dumps(doc))
                with self.assertRaisesRegex(ValueError, error):
                    load_mesh(path, animation_fps=4)

            # Duracao de dois segundos. As derivadas somam 0,75 m no meio.
            t = add("SCALAR", [(0,), (2,)])
            m = add("VEC3", [(0,0,0),(0,1,0),(2,0,0), (-1,0,0),(1,1,0),(0,0,0)])
            animation["samplers"][0].update(input=t, output=m)

            def sample(rate):
                doc["buffers"][0]["byteLength"] = len(data)
                path.with_suffix(".bin").write_bytes(data)
                path.write_text(json.dumps(doc))
                return load_mesh(path, animation_fps=rate)

            mixed = sample(4).clips[0][3]
            self.assertEqual(mixed[4][:3], [2560,0,0])
            self.assertEqual(mixed[-1][-3:], [0,21845,0])
            # Tangentes nulas sao validas. Normalizar a amostra, sem inverter
            # o sinal da segunda chave como se fosse SLERP.
            zero = (0,0,0,0)
            r = add("VEC4", [zero,(0,0,0,1),zero, zero,(-3**.5/2,0,0,-.5),zero])
            animation["samplers"][1].update(input=t, output=r, interpolation="CUBICSPLINE")
            for rate in (4,15,30):
                actor = sample(rate)
                frames = actor.clips[0][3]
                self.assertEqual(len(frames), 2*rate+1)
                self.assertEqual(frames[rate], [2560,0,0,0,0,0,0,-21845,0])
                self.assertEqual(frames[-1][:3], [2048,0,0])
                index = write_pack(Path(tmp)/"cubic.bin", {"actor":actor})
                self.assertEqual(index["actor"]["clips"]["turn"]["ms"], 2000)
            # Uma derivada de 2/s no eixo X produz (0.5,0,0,1) no meio.
            animation["samplers"][1]["output"] = add("VEC4", [
                zero,(0,0,0,1),(2,0,0,0), zero,(0,0,0,1),zero])
            self.assertEqual(sample(4).clips[0][3][4][-3:], [0,9672,0])
            animation["samplers"][1]["output"] = add("VEC4", [
                zero,(0,0,0,1),zero, zero,(0,0,0,-1),zero])
            with self.assertRaisesRegex(ValueError, "nulo"):
                sample(4)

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
