"""Exercise the GLB -> C3M2 -> native renderer path with known texels."""
import base64
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gltf import load_mesh
from modelkit import Mesh, VERTEX_RGB, texture565, write_pack


def fixture(root):
    image = Image.new("RGB", (2, 2))
    image.putdata([0xff, 0xff00, 0xff0000, 0])
    png = io.BytesIO()
    image.save(png, format="PNG")
    # Projected rectangle (20,20)..(140,100), right edge four times as far.
    points = [(-.75,.5,-1), (3,2,-4), (3,-2,-4), (-.75,-.5,-1)]
    raw = b"".join(struct.pack("<3f", *p) for p in points)
    raw += bytes([0,0,255,0,255,255,0,255, 0,1,2,0,2,3,0,0])
    raw += png.getvalue()
    doc = dict(asset=dict(version="2.0"), nodes=[dict(mesh=0)],
               meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,TEXCOORD_0=1), indices=2, material=0)])],
               materials=[dict(doubleSided=True, emissiveFactor=[1,1,1],
                               pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))],
               textures=[dict(source=0,sampler=0)], samplers=[dict(wrapS=33071)],
               images=[dict(bufferView=3,mimeType="image/png")],
               buffers=[dict(byteLength=len(raw))],
               bufferViews=[dict(buffer=0,byteOffset=start,byteLength=size)
                            for start,size in [(0,48),(48,8),(56,6),(64,len(raw)-64)]],
               accessors=[dict(bufferView=0,count=4,componentType=5126,type="VEC3"),
                          dict(bufferView=1,count=4,componentType=5121,normalized=True,type="VEC2"),
                          dict(bufferView=2,count=6,componentType=5121,type="SCALAR")])
    info = json.dumps(doc).encode()
    info += b" " * (-len(info) % 4)
    raw += bytes(-len(raw) % 4)
    glb = root / "wall.glb"
    glb.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28+len(info)+len(raw), len(info), b"JSON")
                    + info + struct.pack("<I4s", len(raw), b"BIN\0") + raw)
    pack = root / "models.bin"
    write_pack(pack, {"wall": load_mesh(glb)})
    assert pack.read_bytes()[:4] == b"C3M1"
    wall = load_mesh(glb, texture_size=64)
    write_pack(pack, {"wall": wall, "copy": wall})
    expected = pack.read_bytes()
    tex = texture565(image, repeat=(False,True))
    assert expected[:4] == b"C3M2" and expected.count(tex) == 1
    assert struct.unpack_from("<4H",tex,8) == (0xf800,0x07e0,0x001f,0)
    mip = load_mesh(glb, texture_size=64, mipmaps=3)
    assert mip.textures[0] == texture565(image, repeat=(False,True), mipmaps=1)
    assert struct.unpack_from("<HHI",mip.textures[0],16) == (1,1,1)
    for bad in (1.5, True, -1, 10):
        try:
            texture565(image,mipmaps=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)

    # External PNG and data URI follow exactly the same pipeline.
    path = root / "wall.gltf"
    (root/"wall.bin").write_bytes(raw)
    (root/"wall.png").write_bytes(png.getvalue())
    doc["buffers"][0]["uri"] = "wall.bin"
    for uri in ["wall.png", "data:image/png;base64,"+base64.b64encode(png.getvalue()).decode()]:
        doc["images"][0] = dict(uri=uri)
        path.write_text(json.dumps(doc))
        other = load_mesh(path, texture_size=64)
        write_pack(pack, {"wall": wall, "copy": other})
        assert pack.read_bytes() == expected
    for mode in ("MASK","BLEND"):
        doc["materials"][0]["alphaMode"] = mode
        path.write_text(json.dumps(doc))
        try:
            load_mesh(path, texture_size=64)
        except ValueError:
            pass
        else:
            raise AssertionError(mode)
    flat = Mesh([("root",None,(0,0,0))])
    flat.add("root", points, [((0,1,2),0xffffff), ((2,3,0),0xffffff)], flat=True,
             texture=tex, uv=[(0,0),(1,0),(1,1),(0,1)])
    assert len(flat.uv) == 6 and tuple(flat.uv[3]) == (2048,2048)
    odd = texture565(Image.new("RGB",(3,9)), mipmaps=9)
    assert struct.unpack_from("<HHI",odd,64) == (1,4,8)
    assert struct.unpack_from("<HHI",odd,80) == (1,2,4)
    assert struct.unpack_from("<HHI",odd,92) == (1,1,0)
    for bad in (odd[:-1], odd+b"\0", odd[:64]+b"\0"*8+odd[72:]):
        try:
            flat.add("root", [], [], texture=bad, uv=[])
        except ValueError as e:
            assert "RGB565" in str(e)
        else:
            raise AssertionError("cadeia invalida")
    checker = Image.new("RGB",(64,64))
    checker.putdata([0xffffff*((x+y)%2) for y in range(64) for x in range(64)])
    panel = Mesh([("root",None,(0,0,0))])
    panel.add("root", [(-1,5,-1),(1,5,-1),(1,5,1),(-1,5,1)],
              [((0,1,2,3),0xffffff,3)], texture=texture565(checker,mipmaps=3),
              # Amostrar no centro dos texels, longe das bordas de arredondamento.
              uv=[(u+1/128,v+1/128) for u,v in [(0,0),(1,0),(1,1),(0,1)]])
    tinted = load_mesh(glb, texture_size=64)
    tinted.colors = dict.fromkeys(range(len(tinted.verts)), (255,0,0))
    tinted.faces = [(a,b,c,col,flags | VERTEX_RGB) for a,b,c,col,flags in tinted.faces]
    leaves = load_mesh(glb, texture_size=64)
    rgba = Image.new("RGBA", (2,2))
    rgba.putdata([(0,0,255,a) for a in (0,255,128,0)])
    leaves.textures[0] = leaves.textures[1] = texture565(rgba, repeat=(False,True), mipmaps=1, alpha=1)
    assert struct.unpack_from("<HHI4H", leaves.textures[0]) == (2,2,69,0xf0,0xff,0xf8,0xf0)
    assert struct.unpack_from("<HHI", leaves.textures[0],16) == (1,1,65)
    clipped = texture565(rgba, alpha=1, cutoff=.6)
    assert struct.unpack_from("<4H",clipped,8) == (0xf0,0xff,0xf0,0xf0)
    write_pack(pack, {"wall":wall, "copy":wall, "panel":panel, "tinted":tinted, "leaves":leaves})
    return pack


with tempfile.TemporaryDirectory() as tmp:
    subprocess.run([sys.argv[1], fixture(Path(tmp))], check=True)
