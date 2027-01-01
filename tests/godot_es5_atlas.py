"""Regressões offline do atlas e do módulo ES5 que nasceram do PinPal em 1024 × 600.

O jogo estourava o atlas de 1024 × 1024 e o limite de 256 KB do require() da
S31. Cada teste cobre uma das correções: glifos só do projeto, camadas paradas
fundidas, TextureRect recortado à tela, empacotador por horizonte, módulo
compacto e acorde de toque no runtime ES5.
"""

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.es5_reference import compact_module
from platforms.godot import build2d  # noqa: E402

HERE = Path(__file__).resolve().parent


class SkylineTest(unittest.TestCase):
    PINPAL = [(1024, 600), (568, 496), (320, 273), (272, 231), (272, 231), (208, 168), (208, 168),
              (160, 126), (128, 119), (340, 104), (96, 96), (96, 96), (292, 24), (292, 24), (292, 24),
              (180, 24), (180, 24), (180, 24), (176, 22), (16, 16)]

    def test_pack_that_overflowed_the_shelves(self):
        images = [Image.new("RGBA", size) for size in self.PINPAL]
        limit = math.floor(1024 / 0.78125)
        rects = build2d.skyline(images, limit)
        self.assertEqual([tuple(rects[i][2:]) for i in range(len(images))], self.PINPAL)
        for x, y, w, h in rects:
            self.assertTrue(0 <= x and x + w + 4 <= limit and y >= 0)
        for i, (x, y, w, h) in enumerate(rects):
            for j in range(i):
                a = rects[j]
                self.assertTrue(x + w + 4 <= a[0] or a[0] + a[2] + 4 <= x or y + h + 4 <= a[1] or a[1] + a[3] + 4 <= y,
                                f"imagens {i} e {j} se sobrepoem")
        self.assertLessEqual(max(y + h for x, y, w, h in rects) * 0.78125, 1024)

    def test_image_wider_than_the_atlas(self):
        build2d.skyline([Image.new("RGBA", (1306, 10))], 1310)
        # a imagem da largura toda encosta na borda direita (a margem de 4 px
        # so separa vizinhos): o Maré Alta tem uma faixa de 1024 px com z = 1
        full = build2d.skyline([Image.new("RGBA", (1310, 10))], 1310)
        self.assertEqual(full, [[0, 0, 1310, 10]])
        for width in (1311, 1400):
            with self.assertRaises(ValueError):
                build2d.skyline([Image.new("RGBA", (width, 10))], 1310)


class CompactModuleTest(unittest.TestCase):
    def test_floats_and_shared_lists(self):
        faces = [[0.5872399806976318, -0.054284900426864624, 9.149999618530273]] * 64
        data = {"a": {"shape": {"faces": faces}}, "b": {"shape": {"faces": list(faces)}},
                "c": [1, 2, 3], "t": "Créditos", "n": None}
        text = compact_module(data)
        self.assertEqual(text.count("var S"), 1)
        self.assertEqual(text.count(":S0}"), 2)
        self.assertLess(len(text), len(json.dumps(data, separators=(",", ":"))) / 2)
        head, body = text.split("module.exports=", 1)
        shared = json.loads(head[len("var S0="):-1])
        body = json.loads(body.strip().rstrip(";").replace("S0", json.dumps(shared)))
        for got, want in zip(body["a"]["shape"]["faces"][0], faces[0]):
            self.assertLess(abs(got - want) / max(1e-300, abs(want)), 1e-5)
        self.assertEqual(body["c"], [1, 2, 3])
        self.assertEqual(body["t"], "Créditos")

    def test_module_loads_in_node(self):
        data = {"faces": [[0.123456789, 1.0, 2.0]] * 70, "copy": [[0.123456789, 1.0, 2.0]] * 70}
        text = compact_module(data)
        script = ("const d = require(process.argv[1]);"
                  "console.log(JSON.stringify([d.faces.length, d.copy === d.faces, d.faces[0][0]]));")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "scenes.js").write_text(text)
            proc = subprocess.run(["node", "--single-threaded", "-e", script, str(Path(tmp) / "scenes.js")],
                                  text=True, capture_output=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [70, True, 0.123457])


class CropViewportTest(unittest.TestCase):
    def test_background_larger_than_the_screen(self):
        image = Image.new("RGBA", (1191, 853), (10, 20, 30, 255))
        node = {"size": [1191, 853], "position": [-84, -127], "children": []}
        cropped = build2d.crop_viewport(node, image, (-84, -127), (1024, 600), False)
        self.assertEqual(cropped.size, (1024, 600))
        self.assertEqual(node["offset"], [84, 127])
        self.assertEqual(image.size, (1191, 853))

    def test_keeps_scrolled_moving_and_mismatched_controls(self):
        image = Image.new("RGBA", (400, 300))
        node = {"size": [400, 300], "children": []}
        self.assertIs(build2d.crop_viewport(node, image, (-100, 0), (1024, 600), True), image)
        node["children"] = [{"type": "AnimationPlayer", "clips": {}}]
        self.assertIs(build2d.crop_viewport(node, image, (-100, 0), (1024, 600), False), image)
        node["children"] = []
        small = Image.new("RGBA", (100, 100))
        self.assertIs(build2d.crop_viewport(node, small, (-100, 0), (1024, 600), False), small)
        self.assertEqual(build2d.crop_viewport(node, image, (-100, 0), (1024, 600), False).size, (300, 300))
        self.assertEqual(node["offset"], [100, 0])


class AtlasTest(unittest.TestCase):
    def data(self):
        png = Image.new("RGBA", (96, 96), (255, 0, 0, 255))
        import base64
        import io
        buffer = io.BytesIO()
        png.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode()
        text = {"type": "Label", "name": "Title", "path": "Title", "visible": True, "children": [], "text": "Créditos",
                "font_size": 20, "color": "ffffffff", "position": [10, 10], "size": [200, 30]}
        layers = {"type": "Control", "name": "Art", "path": "Art", "visible": True, "position": [300, 0],
                  "size": [200, 200], "children": [
                      {"type": "TextureRect", "name": "Rose", "path": "Art/Rose", "visible": True, "image": 0,
                       "stretch_mode": 0, "children": [], "position": [0, 0], "size": [150, 150]},
                      {"type": "TextureRect", "name": "Gold", "path": "Art/Gold", "visible": True, "image": 0,
                       "stretch_mode": 0, "children": [], "position": [50, 50], "size": [150, 150]}]}
        root = {"type": "Control", "name": "Menu", "path": ".", "visible": True, "position": [0, 0], "size": [1024, 600],
                "children": [text, layers]}
        return {"size": [1024, 600], "background": "1a2b3cff", "images": [encoded], "scenes": {"res://menu.tscn": root},
                "scripts": {"res://menu.gd": 'func _ready():\n\t$Title.text = "Olé %d" % 1\n'}, "bullet": True,
                "touch": [["jump", 1, 200, 156, "JUMP"]], "scale": 0.5}

    def test_atlas_fits_with_subset_fonts_and_baked_layers(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            data = self.data()
            build2d.atlas(data, app)
            art = data["scenes"]["res://menu.tscn"]["children"][1]
            self.assertEqual([child["type"] for child in art["children"]], ["TextureRect"])
            baked = Image.open(app / "atlas.png")
        self.assertEqual(tuple(data["atlas"]), baked.size)
        font = data["scenes"]["res://menu.tscn"]["children"][0]["font"]
        self.assertIn("codes", font)
        self.assertIn(ord("é"), font["codes"])
        self.assertNotIn(0xFF, font["codes"])
        self.assertEqual(font["rows"], math.ceil(len(font["codes"]) / 16))
        self.assertEqual(data["padFont"]["codes"], sorted({32} | {ord(c) for c in "JUMP"}))

    def test_layers_cited_by_a_script_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            data = self.data()
            data["scripts"]["res://menu.gd"] += '\n\t$Art/Gold.visible = false\n'
            build2d.atlas(data, app)
        art = data["scenes"]["res://menu.tscn"]["children"][1]
        self.assertEqual([child["name"] for child in art["children"]], ["Rose", "Gold"])

    def test_app1_keeps_the_layers(self):
        # O APP1 estica cada camada em execução: fundir infla o atlas. Com o
        # fundo de 1191 × 853 do PinPal, a fusão de 568 × 496 estourava os 1024.
        with tempfile.TemporaryDirectory() as tmp:
            data = self.data()
            data["app1"] = True
            build2d.atlas(data, Path(tmp))
        art = data["scenes"]["res://menu.tscn"]["children"][1]
        self.assertEqual([child["name"] for child in art["children"]], ["Rose", "Gold"])


class TouchChordTest(unittest.TestCase):
    def test_es5_runtime_splits_chord_buttons(self):
        script = r"""
            var data={touch:[["move_forward+jump",1,0,156,"FORW+JUMP"]],actions:{jump:[0.5,[]],move_forward:[0.5,[]]},keys:{}};
            var viewport={}, globals={}, gdEq=function(){return false;}, sub=function(){return [0,0];}, Storage={};
            var tree={current_scene:{children:[],$inside:true}}, Input;
            """ + (ROOT / "platforms/godot/input2d.js").read_text() + r"""
            var api=createInput();
            api.begin(null,null,{"move_forward+jump":true});
            var both=[api.is_action_pressed("jump"),api.is_action_pressed("move_forward")];
            api.begin(null,null,{});
            console.log(JSON.stringify(both.concat([api.is_action_pressed("jump"),api.is_action_just_released("move_forward")])));"""
        proc = subprocess.run(["node", "--single-threaded", "-e", script], text=True, capture_output=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [True, True, False, True])


if __name__ == "__main__":
    unittest.main()
