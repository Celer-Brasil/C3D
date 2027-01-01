"""Regressoes do exportador e previa opcional com o Godot instalado."""
import base64
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atol_cases import combat, grade, ROUTE, RETURN, foundry, ram, rescue
from platforms.godot import device
from platforms.godot.bundle import sounds, hud_code
from platforms.godot.build import camera_options, convert, package, deploy, level, static_batches, particle_batches
from platforms.godot.gdscript import compile_scene, compile_script
from platforms.godot.rules import compile_methods, compile_resource

GODOT = shutil.which("godot")
CAMERA = dict(valid=True, path="Camera", current=True, eye=[-5, 0, 0], forward=[1, 0, 0],
              fov=90, vertical=True)
TRIANGLE = dict(points=[[0, 0, 0], [0, 1, 0], [0, 0, 1]], indices=[0, 1, 2],
                double=False, glow=False, color=0xff0000)
OBJ = dict(path="Tri", surfaces=[TRIANGLE], at=[0, 1, 0])


class DeviceTest(unittest.TestCase):
    def setUp(self):
        self.manifest = dict(name="Jogo", packageName="local.jogo", api=65)
        self.board = device.Device(["ctl"], "sim", "Jogo", self.manifest)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name)/"Jogo"
        self.app.mkdir()
        (self.app/"app.json").write_text(json.dumps(self.manifest))
        (self.app/"main.js").write_text("System.present();")
        self.info = dict(board="guition-s31", sd=True, api=65)
        self.responses = {
            ("info",): json.dumps(self.info),
            ("ls", "/local/apps"): "",
            ("ls", "/sd"): "/apps",
            ("ls", "/sd/apps"): "/Jogo",
            ("ls", self.board.folder): "main.js\napp.json",
            ("cat", self.board.folder+"/app.json"): json.dumps(self.manifest),
        }

    def test_discovery(self):
        listing = """tty1 usb CELEROS 1|guition-s31|68
tty2 usb CELEROS 1|devkit|68
tty1 usb CELEROS 1|guition-s31|68
ip1 wifi CELEROS 1|guition-s31|68
ip2 wifi CELEROS 1|guition-s31|68 (pareado)"""
        with patch.object(device, "run", return_value=listing):
            self.assertEqual(device.devices(["ctl"]), ["tty1", "ip2"])
        for address in ("", " ", "--help", "a\nb"):
            with self.assertRaises(ValueError):
                device.Device(["ctl"], address, "Jogo", self.manifest)
        with self.assertRaises(ValueError):
            device.Device(["ctl"], "sim", "Outro", self.manifest)

    def test_preflight(self):
        for change in (dict(board="devkit"), dict(sd=False), dict(api=64), dict(api="65")):
            with patch.object(device, "run", return_value=json.dumps(self.info | change)):
                with self.assertRaisesRegex(ValueError, "Guition"):
                    self.board.check()
        for key, value in [(("ls", "/local/apps"), "/Jogo"), (("ls", "/sd/apps"), "/jogo"),
                           (("ls", self.board.folder), "main.js"),
                           (("ls", self.board.folder), "app.json\nsave"),
                           (("cat", self.board.folder+"/app.json"), '{"packageName":"outro"}')]:
            with patch.dict(self.responses, {key: value}), patch.object(device, "run", self.respond):
                with self.assertRaises(ValueError):
                    self.board.transfer(self.app, install=True)
        (self.app/"pasta").mkdir()
        with patch.object(device, "run", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "pacote completo"):
                self.board.transfer(self.app, install=True)

    def respond(self, command, *args, **kwargs):
        self.assertEqual(command, ["ctl", "-p", "sim"])
        return self.responses[args]

    def test_storage(self):
        lines = ["SD OK: 16 bytes relidos, CRC32 12345678", "SD OK: 8209 bytes relidos, CRC32 11223344"]
        with patch.object(device, "run", self.respond):
            self.responses[("sd-check",)] = lines[0]
            with self.assertRaisesRegex(ValueError,"duas releituras"):
                self.board.check_storage()
            self.responses[("sd-check",)] = "\n".join(lines)
            self.assertIn("8209", self.board.check_storage())

    def test_compare(self):
        def read(command, *args, **kwargs):
            if args[:3] == ("apps", "pull", "Jogo"):
                shutil.copytree(self.app, args[-1])
                if corrupt:
                    (Path(args[-1])/"main.js").write_text("System.present()!")
                return "baixado: /sd/apps/Jogo -> temporario"
            return self.respond(command, *args)
        with patch.object(device, "run", read):
            corrupt = False
            self.assertIn("2 arquivos identicos", self.board.transfer(self.app, install=False))
            corrupt = True
            with self.assertRaisesRegex(ValueError, "main.js"):
                self.board.transfer(self.app, install=False)

    def test_deploy(self):
        self.responses[("sd-check",)] = ("SD OK: 16 bytes relidos, CRC32 12345678\n"
                                         "SD OK: 8209 bytes relidos, CRC32 11223344")
        (self.app / "models.bin").write_bytes(b"C3M1")
        key = ("apps", "install", "--sd", "--run", str(self.app))
        self.responses[key] = "instalado: /sd/apps/Jogo (3 arquivos, 3 verificados)\nabrindo: Jogo"
        sdk = Path("sdk")
        with patch.object(device, "executable", return_value=["ctl"]) as executable, \
                patch.object(device, "run", side_effect=self.respond) as run:
            for wrong in [dict(self.info, board="cyd"), dict(self.info, api=61), dict(self.info, sd=False)]:
                self.responses[("info",)] = json.dumps(wrong)
                with self.assertRaises(ValueError):
                    deploy(sdk, "sim", self.app)
            self.responses[("info",)] = json.dumps(self.info)
            folder = ("ls", self.board.folder)
            previous = self.responses[folder]
            self.responses[folder] = previous + "\nsave.dat"
            with self.assertRaisesRegex(ValueError, "save.dat"):
                deploy(sdk, "sim", self.app)
            self.responses[folder] = previous
            deploy(sdk, "sim", self.app)
            executable.assert_called_with(sdk)
            self.assertIn(("sd-check",), [call.args[1:] for call in run.call_args_list])
            installs = [call.args[1:] for call in run.call_args_list if call.args[1] == "apps"]
            self.assertEqual(installs, [key])

    def test_install(self):
        self.responses[("ls", "/sd/apps")] = ""
        receipt = "instalado: /sd/apps/Jogo (2 arquivos, 2 verificados)\nabrindo: Jogo"
        with patch.object(device, "run", self.respond):
            for oversize in (False, True):
                flags = ["--pula-lint"] if oversize else []
                key = ("apps", "install", "--sd", *flags, "--run", str(self.app))
                for bad in ("", receipt.splitlines()[0], receipt.replace("2 verificados","1 verificado")):
                    self.responses[key] = bad
                    with self.assertRaisesRegex(ValueError, "confirmou"):
                        self.board.transfer(self.app, install=True, allow_oversize=oversize)
                self.responses[key] = receipt
                self.assertIn("2 arquivos verificados",
                              self.board.transfer(self.app, install=True, allow_oversize=oversize))

    def test_native_to_script(self):
        import hashlib

        self.manifest["packageName"] = "local.c3d.jogo"
        (self.app/"app.json").write_text(json.dumps(self.manifest))
        (self.app/"scenes.js").write_text("module.exports={};")
        previous = self.manifest | {"requires": ["native"]}
        self.responses[("ls", self.board.folder)] += "\nworld.bin\nscenes.js"
        self.responses[("cat", self.board.folder+"/app.json")] = json.dumps(previous)

        def read(command, *args, **kwargs):
            if args[:3] == ("apps", "pull", "Jogo"):
                remote = Path(args[-1])
                remote.mkdir()
                data = dict(native2d=True, world_sha256=hashlib.sha256(b"CLRN").hexdigest())
                (remote/"scenes.js").write_text("module.exports="+json.dumps(data)+";\n")
                (remote/"world.bin").write_bytes(blob)
                return "baixado: /sd/apps/Jogo -> temporario"
            if args[:2] == ("apps", "install"):
                return "instalado: /sd/apps/Jogo (3 arquivos, 3 verificados)\nabrindo: Jogo"
            return self.respond(command, *args)

        with patch.object(device, "run", read):
            blob = b"alterado"
            with self.assertRaisesRegex(ValueError, "world.bin"):
                self.board.transfer(self.app, install=True)
            blob = b"CLRN"
            self.assertIn("3 arquivos verificados", self.board.transfer(self.app, install=True))

    def test_install_under_native_folder(self):
        staged = []
        def inspect(command, *args, **kwargs):
            if args[:2] != ("apps", "install"):
                return self.respond(command, *args)
            folder = Path(args[-1])
            self.assertNotIn("native", folder.parts)
            self.assertEqual(folder.name, self.board.name)
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()},
                             {p.name: p.read_bytes() for p in self.app.iterdir()})
            staged.append(folder)
            return "instalado: /sd/apps/Jogo (2 arquivos, 2 verificados)\nabrindo: Jogo"

        nested = self.app.parent/"native"/self.board.name
        shutil.copytree(self.app, nested)
        with patch.object(device, "run", inspect):
            self.board.transfer(nested, install=True)
        self.assertFalse(staged[0].exists())

    def test_cli_error(self):
        failure = subprocess.CompletedProcess([], 1, "privado", "privado")
        with patch.object(subprocess, "run", return_value=failure):
            with self.assertRaisesRegex(ValueError, "interrompida") as error:
                device.run(["ctl"], "apps", "install")
            self.assertNotIn("privado", str(error.exception))
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("ctl", 25)):
            with self.assertRaisesRegex(ValueError, "conexao"):
                self.board.check()


class ExportTest(unittest.TestCase):
    def test_model_block(self):
        from platforms.godot.build import compress_models
        raw = bytes(range(251)) * 1100 + b"trailer"
        block = compress_models(raw)
        self.assertLess(len(block), len(raw))
        with tempfile.TemporaryDirectory() as tmp:
            compiler = Path(tmp) / "block"
            subprocess.run(["c++", "-std=c++17", "-I", ROOT, "-o", compiler, "-x", "c++", "-"],
                           input=r"""
#include <cstdint>
#include <cassert>
#include <cstdio>
#include "core/lz4.inc"
int main() {
    static uint8_t packed[300000], raw[251*1100+7];
    const unsigned n = std::fread(packed, 1, sizeof(packed), stdin);
    assert(!unpackBlock(packed,n-1,raw,sizeof(raw)));
    assert(!unpackBlock(packed,n,raw,sizeof(raw)-1));
    const uint8_t bad[] = {0,0,0,0};
    assert(!unpackBlock(bad,sizeof(bad),raw,sizeof(raw)));
    assert(unpackBlock(packed,n,raw,sizeof(raw)));
    std::fwrite(raw,1,sizeof(raw),stdout);
}
""", text=True, check=True)
            self.assertEqual(subprocess.check_output([compiler], input=block), raw)

    def test_s31_zip(self):
        import zipfile
        from platforms.godot.archive import archive, validate_app1
        for shared in ("s31.gd", "path_track.gd", "retarget.gd", "rig_builder.gd",
                       "rig_map.gd", "rig_view.gd", "rig_studio.gd"):
            fixed = ROOT/"platforms/godot/addons/c3d_fixed"/shared
            self.assertEqual(fixed.read_bytes(), (ROOT/"examples/godot/addons/c3d"/shared).read_bytes())
        with tempfile.TemporaryDirectory() as temp:
            app = Path(temp)/"Exemplo"
            app.mkdir()
            (app/"app.json").write_text(json.dumps(dict(main="main.clrn", requires=["native"])))
            (app/"main.clrn").write_bytes(b"CLRN" + bytes(108) + b"APP1" + bytes(13))
            target = Path(temp)/"Destino local.zip"
            validate_app1(app)
            for store in (False, True):
                archive(app,target,store)
                with zipfile.ZipFile(target) as f:
                    self.assertEqual(f.namelist(),["Exemplo/app.json","Exemplo/main.clrn"])
                    self.assertEqual(f.read("Exemplo/main.clrn"),(app/"main.clrn").read_bytes())
                    self.assertEqual(f.getinfo("Exemplo/main.clrn").compress_type,
                                     zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED)
                first = target.read_bytes()
                archive(app,target,store)
                self.assertEqual(first,target.read_bytes())
            with self.assertRaises(ValueError):
                archive(app,app/"Destino.zip")
            with patch.object(zipfile.ZipFile,"read",return_value=b"invalido"):
                with self.assertRaises(ValueError):
                    archive(app,target)
            for name, content in [
                ("fallback.js", b"System.present()"), ("game.gd", b"extends Node"),
                ("app.json", b'{"main":"main.js"}'), ("main.clrn", b"CLRN" + bytes(125)),
            ]:
                with self.subTest(name=name):
                    file = app / name
                    previous = file.read_bytes() if file.exists() else None
                    file.write_bytes(content)
                    with self.assertRaises(ValueError):
                        validate_app1(app)
                    self.assertEqual(first, target.read_bytes())
                    if previous is None:
                        file.unlink()
                    else:
                        file.write_bytes(previous)

    def test_postcard_depth(self):
        from platforms.godot.postcard import render
        def triangle(z, color):
            verts = [[x,y,z,0,0,1,*color,0,-1] for x,y in ((0,0),(7,0),(0,7))]
            return dict(vertices=verts,indices=[0,1,2])
        near, far = triangle(1,[1,0,0]), triangle(4,[0,0,1])
        for pieces in ([near,far],[far,near]):
            rgb, mask = render(dict(area=[1,1,6,6],sun=[0,0,1],light=[1,1,1],fill=[1,1,1],
                                    pieces=pieces),8,8)
            self.assertFalse(mask[0,0] or mask[6,6])
            self.assertTrue(mask[2,2])
            self.assertEqual(rgb[2,2].tolist(),[255,0,0])

    def test_fixed_backdrops(self):
        import numpy as np
        from PIL import Image
        from platforms.godot.fixed import fixed_room, prepare_plates
        view = dict(name="tela",zone=[[0,0,4,4]],eye=[0,0,1.6],fwd=[0,1,0],
                    right=[1,0,0],up=[0,0,1],focal=0.5)
        room = dict(views=[view],size=[4,4],ambient=0,lights=[],doors=[],spots={},foes=[],solids=[])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"room.json").write_text(json.dumps(room))
            (root/"0.json").write_text(json.dumps(view))
            Image.new("RGB",(64,64),"blue").save(root/"0.png")
            np.save(root/"0.npy",np.ones((64,64),dtype=np.float32)*6)
            fixed_room(room,root,root/"antes.bin",(64,64))
            stage,packed,target = root/"fundos",root/"cache",root/"sala.bin"
            prepare_plates(root,stage,"base",(64,64))
            meta = json.loads((stage/"c3d.json").read_text())

            def export():
                return fixed_room(room,stage,target,(64,64),plates=meta,packed=packed,sign_z=2.12)

            export()
            expected = (root/"antes.bin").read_bytes()
            self.assertEqual(expected,target.read_bytes())
            room["doors"] = [{"at":[0,4]}]
            view["zone"] = [[0,0,6,5]]
            with patch("platforms.godot.fixed.pack_room",side_effect=AssertionError("recompressao")):
                current = export()["views"][0]
                self.assertEqual(current["zone"],view["zone"])
                self.assertEqual(current["signs"],[[0,1.45]])
            packed.write_bytes(packed.read_bytes()[:-8])
            export()
            self.assertEqual(expected,target.read_bytes())
            original = (stage/"0.depth").read_bytes()
            (stage/"0.depth").write_bytes(b"")
            with self.assertRaisesRegex(ValueError,"fundo alterado"):
                export()
            (stage/"0.depth").write_bytes(original)
            prepare_plates(root,stage,"base",(64,64),compress_depth=True)
            meta = json.loads((stage/"c3d.json").read_text())
            self.assertTrue((stage/"0.depth").read_bytes().startswith(b"C3DZ"))
            packed.unlink()
            export()
            self.assertEqual(expected,target.read_bytes())
            view["focal"] = .55
            with self.assertRaisesRegex(ValueError,"focal mudou"):
                export()

    @unittest.skipUnless(shutil.which("node"), "requer Node")
    def test_json_types(self):
        source = """func valido(d) -> bool:
    if d is not Dictionary or d.get("sala") is not String or d.get("itens") is not Array:
        return false
    var v = d.get("vida")
    return typeof(v) in [TYPE_INT,TYPE_FLOAT] and is_finite(v) and d.get("ok") is bool and "ok" in d.keys()
"""
        js = compile_methods(source, ["valido"], {}, {}, scalar=True)
        subprocess.run(["node", "-e", js + """
var d={sala:"teste",itens:[],ok:true,vida:1.5};
if(!gd_valido(null,d)) throw Error("valido");
[null, [], {}, Object.create(d), {sala:1,itens:[],ok:true,vida:1}].forEach(function(x){
    if(gd_valido(null,x)) throw Error("estrutura");
});
[true,NaN,Infinity,"1",null,undefined,{}].forEach(function(x){
    d.vida=x; if(gd_valido(null,d)) throw Error("numero");
});
"""], check=True)
        with self.assertRaises(ValueError):
            compile_methods(source.replace("[TYPE_INT,TYPE_FLOAT]", "[TYPE_INT]"), ["valido"], {}, {})

    @unittest.skipUnless(shutil.which("node"), "requer Node")
    def test_fixed_routes_and_cycles(self):
        addon = ROOT/"platforms/godot/addons/c3d_fixed"
        gd = "\n".join((addon/name).read_text() for name in ("routes.gd","cycles.gd","canvas.gd"))
        js = compile_methods(gd, ["shortest_path","cycle_index","cycle_at","caixa","barra"],
                             {"comandos":"ops"}, {}, scalar=True)
        subprocess.run(["node","-e",js+"""
const assert = require("assert");
const g = {a:["b","d"],b:["a","c"],c:["d","b"],d:["a","c"]};
assert.deepStrictEqual(gd_shortest_path(null,g,"a","c",[]),["b","c"]);
assert.deepStrictEqual(gd_shortest_path(null,g,"c","a",[]),["b","a"]);
assert.deepStrictEqual(gd_shortest_path(null,g,"a","c",["b","c"]),["d","c"]);
assert.deepStrictEqual(gd_shortest_path(null,g,"a","c",["b","d"]),[]);
const track = {channels:[2,1,0],ends:[100,300,400],duration:400};
assert.deepStrictEqual([-1,0,99,100,299,300,400,810].map(t=>gd_cycle_at(null,track,t)),[0,2,2,1,1,0,2,2]);
assert.strictEqual(gdCount([[1],2,[1]],[1]),2);
const panel={ops:[]};
for(const n of [-1,5,12]) gd_barra(panel,1,2,55,10,n,10,3,4);
assert.deepStrictEqual(panel.ops.map(op=>op[3]),[55,55,27,55,55]);
"""],check=True)

    @unittest.skipUnless(shutil.which("node"), "requer Node")
    def test_grid_navigation(self):
        source = (Path(__file__).resolve().parents[1]/"platforms/godot/addons/c3d_fixed/canvas.gd").read_text()
        js = compile_methods(source, ["cursor_grade"], {}, {}, scalar=True)
        subprocess.run(["node", "-e", js + """
const assert = require("assert");
for (let i=0;i<12;i++) {
    const x=i%4, row=i-x;
    assert.strictEqual(gd_cursor_grade(null,i,-1,0,4,12),row+(x+3)%4);
    assert.strictEqual(gd_cursor_grade(null,i,1,-1,4,12),(row+8)%12+(x+1)%4);
}
assert.strictEqual(gdPosmod(7,-3),-2);
assert.strictEqual(gdPosmod(-6,3),0);
assert.throws(()=>gdPosmod(1,0));
"""], check=True)

    @unittest.skipUnless(shutil.which("node"), "requer Node")
    def test_callable_parameters(self):
        gd = """func escolher(n: int, livre: Callable, r: Dictionary) -> int:
    for i in range(n):
        if livre.call(i,r):
            return i
    return -1
func iniciar(relogio: Callable) -> int:
    return relogio.call()
"""
        js = compile_methods(gd, [], {}, {})
        resource = compile_resource(gd, {}, ["escolher","iniciar"])
        subprocess.run(["node", "-e", js + "var api=" + resource + """;var r={n:0};
function consulta(i,s){s.n++;return i===2;}
if(api.escolher(8,consulta,r)!==2 || r.n!==3) throw Error("curto circuito");
if(api.escolher(2,consulta,r)!==-1 || r.n!==5) throw Error("sem alvo");
if(api.iniciar(function(){return 75;})!==75) throw Error("sem argumentos");
"""], check=True)
        for bad in (gd.replace("livre: Callable", "livre"), gd.replace("livre.call", "r.call"),
                    gd.replace("livre.call", "r.alvo.call"), gd.replace("relogio: Callable", "relogio: int")):
            with self.assertRaisesRegex(ValueError, "parametro Callable"):
                compile_resource(bad, {}, ["escolher","iniciar"])

    def test_dictionary_values(self):
        source = 'func estado(i):\n    return {"turno":i,"ficha":{"canal":i+1},"ativo":true}\n'
        js = compile_methods(source, ["estado"], {}, {}, scalar=True)
        subprocess.run(["node", "-e", js + """
var a=gd_estado(null,2), b=gd_estado(null,3);
if(a.turno!==2 || b.ficha.canal!==4 || !b.ativo || a.ficha===b.ficha) throw Error("campos");
"""], check=True)
        for key in ('i', '2', '"turno"', '"__proto__"'):
            with self.assertRaises(ValueError):
                compile_methods(source.replace('"ativo"',key),["estado"],{},{})

    def test_resource_scope(self):
        gd = """func valor(x: int) -> int:
    return dobro(x) + base
func dobro(x: int) -> int:
    return 2*x
func inicio() -> int:
    return base
"""
        js = compile_methods(gd, [], {}, {})
        for name, base in (("a",3),("b",8)):
            obj = compile_resource(gd, {"base":base}, ["valor","inicio"], internal=["dobro"])
            js += f"\nvar {name}={obj};"
        subprocess.run(["node", "-e", js + """
if(a.valor(7)!==17 || b.valor(7)!==22 || a.inicio()!==3 || a.dobro || typeof gd_dobro!=="undefined")
    throw Error("Escopo de Resource");
"""], check=True)
        for names in ([], ["valor","valor"], ["ausente"]):
            with self.assertRaises(ValueError):
                compile_resource(gd, {}, names)

    def test_panel_strings(self):
        gd = 'func abrir(s: String) -> Array:\n\tmatch s:\n\t\t"Menu", "Tela2":\n\t\t\treturn s.split(" ")\n\treturn []\n'
        js = compile_methods(gd, ["abrir"], {}, {}, scalar=True)
        self.assertIn('.split(" ")',js)
        for sep in ('""', 's', '" ", false'):
            with self.assertRaises(ValueError):
                compile_methods(gd.replace('split(" ")','split('+sep+')'), ["abrir"], {}, {}, scalar=True)

    def test_camera(self):
        options = camera_options([CAMERA, dict(CAMERA, current=False)], [OBJ])
        self.assertEqual(options["target"], [0, 0, 0])
        self.assertEqual(options["distance"], 5)
        self.assertAlmostEqual(options["focal"], 300 / 1024)
        self.assertAlmostEqual(abs(options["yaw"]), 180)
        with self.assertRaisesRegex(ValueError, "c3d_deadzone"):
            level(dict(grade(), cameras=[dict(CAMERA, deadzone=.4)]), "", {})
        horizontal = camera_options([dict(CAMERA, vertical=False)], [OBJ])
        self.assertAlmostEqual(horizontal["focal"], 0.5)
        for cameras in [[], [CAMERA, CAMERA], [dict(CAMERA, valid=False)],
                        [dict(CAMERA, forward=[0, 0, -1])]]:
            with self.assertRaises(ValueError):
                camera_options(cameras, [OBJ])

    def test_batches(self):
        tile = dict(TRIANGLE, texture=0, repeat=True, uv=[[0, 0], [0, 1], [1, 0]])
        group = [dict(OBJ, surfaces=[tile], at=[x, -0.7, 0.232]) for x in (-50, 0, 1, 2, 50)]
        batches = list(static_batches(group))
        self.assertEqual([len(b["surfaces"]) for b in batches], [1, 3, 1])
        for batch in batches:
            self.assertTrue((batch["at"][2]*1000).is_integer())
            for part in batch["surfaces"]:
                source = group.pop(0)
                self.assertEqual(part["uv"], tile["uv"])
                for a, b in zip(part["points"], tile["points"]):
                    for k in range(3):
                        self.assertAlmostEqual(a[k]+batch["at"][k], b[k]+source["at"][k], delta=1/4096)
        self.assertEqual(len(list(static_batches([OBJ] * 683))), 2)
        with self.assertRaisesRegex(ValueError, "alcance"):
            list(static_batches([dict(OBJ, at=[256, 0, 0])]))

    def test_keep_referenced_mesh(self):
        control = dict(OBJ, path="Raiz/A", script=dict(file="A.gd", params={},
                       source='extends MeshInstance3D\n@onready var alvo = $"../B"\n'
                              'func _ready() -> void:\n    alvo.visible = false'))
        scenery = [dict(OBJ, path=f"Raiz/M{i}") for i in range(30)]
        scenery.append(dict(OBJ, path="Raiz/B", at=[4, 3, 0]))
        models, setup, _, _ = level(dict(objects=[control], scenery=scenery, lights=[], cameras=[CAMERA]), "", {})
        self.assertEqual(len(models), 3)
        self.assertEqual(setup["objects"][1]["x"], 4)

    def test_rig_and_emitter(self):
        bones = [dict(name="base", parent=-1, pivot=[0,0,0], offset=[0,0,0]),
                 dict(name="tip", parent=0, pivot=[0,0,1], offset=[0,0,1])]
        surface = dict(TRIANGLE, joints=[0,0,1], colors=[0xff0000,0x00ff00,0x0000ff])
        obj = dict(OBJ, surfaces=[surface], bones=bones)
        mesh = convert(obj)
        self.assertEqual(mesh.verts[2][2], 1)
        self.assertEqual(list(mesh.verts[2][0]), [0,0,0])
        self.assertEqual(mesh.colors[2], (0,0,255))
        with self.assertRaisesRegex(ValueError, "indices de ossos"):
            convert(dict(obj, surfaces=[dict(surface, joints=[0,0,2])]))
        items = [([0,0,0], [0,0,1], i/50, 1.0) for i in range(50)]
        parts = list(particle_batches(dict(OBJ, particles=dict(items=items))))
        self.assertEqual([len(convert(p).bones) for p in parts], [24,24,5])
        self.assertEqual([p for b in parts for p in b["particles"]["items"]], items)

    def test_projected_ocean(self):
        with self.assertRaisesRegex(ValueError, "c3d_ocean"):
            level(dict(grade(), ocean=True), "", {})
        with self.assertRaisesRegex(ValueError, "c3d_storm"):
            level(dict(grade(), events=dict(storm="Tempo.invalido")), "", {})
        self.native_test("#define C3D_OCEAN\n" + compile_scene([OBJ]), """
int main() {
    static c3d::State s{};
    s.w=512; s.h=300; s.zoom=371; s.pixelScale=2; s.valid=1;
    s.eye={-5,0,11}; s.target={0,0,0}; aim(s);
    for (int actors=0; actors<=5000; ++actors) {
        s.visible=actors;
        assert(prepareOcean(s,75));
        int sum=actors;
        for (int j=0; j<75; ++j)
            sum+=s.ocean.segments[j]+s.ocean.segments[j+1];
        assert(sum==10000);
    }
    int changed=0;
    uint32_t before[512]{};
    for (int frame=0; frame<2; ++frame) {
        s.ocean.storm=float(frame);
        s.visible=1151;
        advanceOcean(s,.2f);
        assert(prepareOcean(s,75));
        int total=s.visible;
        for (int j=0; j<75; ++j) {
            auto& work=s.work[(j/kOceanGroup)%2];
            for (auto& row:work.px) for (auto& pixel:row) pixel=0;
            paintOcean(s,work,j,j*4,j*4+4);
            total+=s.ocean.painted[j];
            for (auto& row:work.px) {
                for (int x=0; x<512; ++x) assert(row[x]>>16);
                assert(!row[512]);
            }
            if (j==50) for (int x=0; x<512; ++x) {
                if (frame==0) before[x]=work.px[0][x]>>16;
                else changed+=before[x]!=(work.px[0][x]>>16);
            }
        }
        assert(total==10000);
    }
    assert(changed>400);
    // Mesmo local, rumos opostos. A altura coincide e os dois momentos invertem.
    s.visibleMask = s.ocean.hulls = 3;
    s.ocean.active = true;
    s.object[1].yaw = 32768;
    for (int i=0; i<2; ++i) s.ocean.hull[i] = {.68f,.39f,{},{}};
    float lift=0, pitch=0, roll=0;
    for (int i=0; i<400; ++i) {
        advanceOcean(s,i%60==0 ? .2f : .02f);
        auto a = s.ocean.hull[0].pose, b = s.ocean.hull[1].pose;
        assert(size(a.x-b.x)<1e-5f && size(a.y+b.y)<1e-5f && size(a.z+b.z)<1e-5f);
        assert(size(a.x)<.25f && size(a.y)<.4f && size(a.z)<.5f);
        lift=max(lift,size(a.x)); pitch=max(pitch,size(a.y)); roll=max(roll,size(a.z));
    }
    assert(lift>.05f && pitch>.04f && roll>.04f);
    assert(s.object[0].pos.z==0 && s.object[1].pos.z==0);
}
""")

    def test_visibility_budget(self):
        scene = grade()
        tiles = scene["regions"]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            app = folder / "Grade"
            app.mkdir()
            (folder / "behaviors.inc").write_text(package(scene, app))
            # SetPack loads the model. The first step applies the compiled scene commands.
            commands = b"1 0\n-1 0 0\n"
            self.assertEqual(int.from_bytes((app / "models.bin").read_bytes()[4:8], "little"), 1)
            binary = folder / "preview"
            subprocess.run(["c++", "-std=c++17", "-O2", "-I", folder, ROOT / "platforms/godot/preview.cpp",
                            "-o", binary], check=True)
            env = dict(os.environ, NODE_PATH=str(app))
            env.pop("C3D_TOUCH_TRACE", None)
            result = subprocess.check_output([binary, app / "models.bin", folder / "grade.ppm", "0"],
                                             input=commands, env=env)
            self.assertIn(b"5000 triangulos rasterizados, 0 descartes", result)
            # Dois buffers retidos. Mover a camera depois de reutilizar a
            # projecao deve dar a mesma imagem de uma pintura desde o inicio.
            still = (folder/"grade.ppm").read_bytes()
            orbit = b"9 200\n13 0\n-1 20 0\n"
            moved = folder / "orbita.ppm"
            subprocess.run([binary, app/"models.bin", moved, "0"], check=True,
                           input=commands+orbit, env=env, stdout=subprocess.PIPE)
            self.assertNotEqual(still, moved.read_bytes())
            resumed = folder / "retida.ppm"
            result = subprocess.check_output([binary, app/"models.bin", resumed, "0"],
                input=commands+b"-1 20 0\n"*7+orbit, env=dict(env, C3D_BENCH="1", C3D_VERIFY_RETAINED="1"))
            self.assertIn(b"5000 triangulos rasterizados, 0 descartes", result)
            self.assertIn(b"C3D_PROFILE mode=retained samples=8", result)
            self.assertEqual(moved.read_bytes(), resumed.read_bytes())
            env.pop("C3D_VERIFY_RETAINED", None)
            for mode, expected in (("retained", "retained"), ("1", "full")):
                result = subprocess.check_output([binary, app/"models.bin", resumed, "0"],
                    input=commands+b"-1 20 0\n"*7+orbit, env=dict(env, C3D_BENCH=mode))
                line = next(r for r in result.decode().splitlines() if r.startswith("C3D_PROFILE "))
                stats = dict(pair.split("=") for pair in line.split()[1:])
                self.assertEqual((stats["mode"], stats["samples"]), (expected, "8"))
                times = [float(stats[k]) for k in ("p50_ms", "p95_ms", "p99_ms")]
                self.assertEqual(times, sorted(times))
                self.assertGreater(float(stats["paint_ms"]), 0)
                self.assertEqual(moved.read_bytes(), resumed.read_bytes())
        with self.assertRaisesRegex(ValueError, "5001 triangulos simultaneos"):
            level(dict(scene, objects=[OBJ]), "", {})
        with self.assertRaisesRegex(ValueError, "25 objetos simultaneos"):
            level(dict(scene, regions=[dict(tiles[0], surfaces=[TRIANGLE])]*25), "", {})

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_atol(self):
        # Parar em cada cristal e cruzar a antiga barreira de 32 m nos dois eixos.
        route = [[200 + dx, 300 + dy] for n, dx, dy in ROUTE + RETURN for _ in range(n)]
        ref, cargo, slots, image = self.replay_atol(route)
        self.assertEqual(ref[2:4], [5, "Por um triz!"])
        self.assertEqual(ref[7:9], [True, 0])
        self.assertEqual(cargo, [0, 0, 0, False, False, 1, 0])
        self.assertEqual([slots[i][5] for i in range(1, 6)], ["0"]*5)
        self.assertEqual(slots[8][5], "0")
        self.assertEqual(image.getpixel((918, 495))[:3], (255, 255, 255))
        # As duas fisicas podem escolher desvios distintos na perseguicao.
        # Cada marcador deve seguir a posicao efetiva da respectiva sentinela.
        for k in (0, 1):
            self.assertGreater(ref[5+k], 32)
            x, z = map(float, slots[6+k][2:4])
            self.assertGreater(abs(x), 2)
            red, green, blue = image.getpixel((round(918 + x * 1.6), round(493 + z * 1.6)))[:3]
            self.assertTrue(red > 220 and green < 90 and blue < 90)

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_corsairs(self):
        ref, cargo, slots, _ = self.replay_atol(combat())
        self.assertEqual(ref[8], 1)
        self.assertEqual(cargo[2], 3)
        # Tres afundados e os quatro projeteis recolhidos na C3D.
        self.assertEqual([slots[i][5] for i in range(10, 17)], ["0"] * 7)

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_ramming(self):
        ref, _, slots, _ = self.replay_atol(ram())
        self.assertEqual(ref[8], 3)  # choque direto atravessa os escudos
        self.assertGreater(float(slots[14][2]), 5.0)  # recuo do corsario

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_tow(self):
        ref, _, slots, _ = self.replay_atol(rescue())
        self.assertEqual(ref[8], 2)
        self.assertEqual(list(map(float, slots[0][2:4])), [0, 1.25])

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_expedition(self):
        ref, cargo, slots, _ = self.replay_atol(foundry(), beach=True)
        self.assertEqual(cargo, [0, 3, 0, True, True, 3, 3])
        self.assertEqual(ref[2], 2)
        self.assertEqual([slots[i][5] for i in range(1, 6)], ["0","0","1","1","1"])
        self.assertEqual(slots[8][5], "1")
        self.assertAlmostEqual(float(slots[8][2]), ref[0], delta=0.005)
        self.assertAlmostEqual(float(slots[8][3]), ref[1], delta=0.005)
        self.assertLess(abs(ref[0]-40) + abs(ref[1]-33), 1.0)
        for k in (0, 1):
            self.assertAlmostEqual(float(slots[6+k][2]), ref[9+k], delta=0.01)
            self.assertAlmostEqual(float(slots[6+k][3]), ref[11+k], delta=0.01)

    def replay_atol(self, route, beach=False):
        project = ROOT / "examples/atol"

        def snapshot():
            return {p.relative_to(project): p.read_bytes() for p in project.rglob("*")
                    if p.is_file() and ".godot" not in p.parts}

        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "route.json"
            trace.write_text(json.dumps(route))
            env = dict(os.environ, C3D_TRACE_STATE="1", C3D_BENCH="1", C3D_VERIFY_RETAINED="all",
                       C3D_TOUCH_TRACE=str(trace),
                       PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
            before = snapshot()
            fixture = Path(tmp) / "renderer"
            shutil.copytree(project, fixture, ignore=shutil.ignore_patterns(".godot"))
            shutil.copytree(ROOT / "examples/godot/addons/c3d", fixture / "addons/c3d")
            output = subprocess.check_output([sys.executable, ROOT / "tests/render_trace.py", fixture, "res://atol.tscn"],
                                             env=env, text=True, timeout=90, stderr=subprocess.STDOUT)
            self.assertNotIn("ERROR", output)
            self.assertEqual(before, snapshot())
            self.assertIn("mundo=22413 simultaneos<=4495", output)
            self.assertIn("C3D_WARM 1", output)
            hulls = {int(row[1]): list(map(float, row[2:])) for row in map(str.split, output.splitlines())
                     if row and row[0] == "C3D_HULL"}
            self.assertEqual(set(hulls), {0, 8, 10, 11, 14})
            self.assertNotAlmostEqual(hulls[0][0], .42, places=5)
            self.assertGreater(abs(hulls[0][1]) + abs(hulls[0][2]), .0001)
            if beach:
                self.assertEqual(hulls[0], hulls[8])
            bench = re.search(r"C3D_BENCH frames=(\d+) submitted=(\d+) rasterized=(\d+) dropped=(\d+)", output)
            frames, submitted, drawn, dropped = map(int, bench.groups())
            self.assertEqual(frames, len(route))
            self.assertTrue(0 < drawn <= min(submitted, 10000))
            surf = re.search(r"C3D_SURF frames=(\d+) min=(\d+) max=(\d+)", output)
            self.assertIsNotNone(surf)
            at_sea, low, high = map(int, surf.groups())
            self.assertEqual((low, high), (10000, 10000))
            if beach:
                sway = re.search(r"C3D_SWAY frames=(\d+) min=(\d+) max=(\d+)", output)
                self.assertIsNotNone(sway)
                samples, least, most = map(int, sway.groups())
                self.assertGreater(samples, 900)
                self.assertEqual((least, most), (10000, 10000))
            else:
                samples = 0
            self.assertEqual(at_sea + samples, frames)
            self.assertEqual(dropped, 0)
            copy = Path(tmp) / "jogo"
            shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".godot"))
            log = subprocess.check_output([GODOT, "--headless", "--fixed-fps", "50", "--path", copy,
                                           "-s", ROOT / "tests/atol.gd"], env=env, text=True,
                                          timeout=15, stderr=subprocess.STDOUT)
            self.assertNotIn("ERROR", log)
            ref = json.loads(next(line.split(" ", 1)[1] for line in log.splitlines() if line.startswith("ATOL ")))
            count, lift, pitch, roll, motor = json.loads(next(
                line[7:] for line in log.splitlines() if line.startswith("FLUTUA ")))
            tactics, waypoints, storm, wind, hull, hits, tows, enemy = json.loads(next(
                line[6:] for line in log.splitlines() if line.startswith("FROTA ")))
            sky = re.search(r"C3D_SKY day=(\d+) night=(\d+) dawn=(\d+) rain=(\d+) bolt=(\d+)", output)
            self.assertIsNotNone(sky)
            day, night, dawn, rain, bolt = map(int, sky.groups())
            surface = re.search(r"C3D_SURFACE shadows=(\d+) mirrors=(\d+) warnings=(\d+) strikes=(\d+)", output)
            self.assertIsNotNone(surface)
            shadows, mirrors, warnings, strikes = map(int, surface.groups())
            self.assertEqual(shadows, frames)
            self.assertEqual(mirrors, at_sea)
            if route == combat():
                self.assertGreater(warnings, 100)
                self.assertEqual(strikes, 2)
            climate = json.loads(next(line[6:] for line in log.splitlines() if line.startswith("CLIMA ")))
            self.assertGreater(day, 0)
            self.assertEqual([bool(rain), bool(bolt), bool(night), bool(dawn)], climate)
            if route == ram():
                self.assertEqual((hull, hits, enemy), (4, 1, 1))
            if route == rescue():
                self.assertEqual((hull, tows), (5, 1))
                self.assertGreater(night, 350)
                self.assertGreater(dawn, 400)
            if ref[7]:
                self.assertGreater(waypoints, 5)
                self.assertTrue(tactics & (1 << 1))  # interceptacao por A*
                self.assertLess(hull, 5)
            if route == combat():
                self.assertTrue(storm and wind)
                self.assertGreater(rain, 280)
                self.assertGreater(bolt, 15)
                view = next(line.split() for line in output.splitlines() if line.startswith("C3D_SCENE "))
                self.assertAlmostEqual(float(view[2]), 0, delta=.001)
                self.assertGreater(abs(ref[0]), .1)  # a lancha deriva, a camera filtra
                self.assertLessEqual(abs(float(view[4])-3.75-ref[1]), .451)
                self.assertTrue(tactics & (1 << 4))  # esquiva de bala
                self.assertIn("SALVA true", log)
                self.assertEqual(count, 4)
                self.assertGreater(min(lift, pitch, roll), .03)
            if beach:
                self.assertGreater(night, 350)  # o relogio sobrevive aos desembarques
                self.assertTrue(motor)
                self.assertIn("SIRIS [true,true,true]", log)
            cargo = json.loads(next(line[6:] for line in log.splitlines() if line.startswith("CARGA ")))
            slots = {int(row[1]): row for row in map(str.split, output.splitlines()) if row and row[0] == "C3D_SLOT"}
            for k in (0, 1):
                self.assertAlmostEqual(float(slots[0][2+k]), ref[k], delta=0.005)
            self.assertAlmostEqual(abs(float(slots[0][4])), abs(ref[4]), delta=0.0002)
            from PIL import Image
            with Image.open(ROOT / "build/godot/Atol.png") as image:
                return ref, cargo, slots, image.copy()

    @unittest.skipUnless(GODOT, "Godot necessario")
    def test_spatial_and_lightning(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "Atol"
            shutil.copytree(ROOT / "examples/atol", project, ignore=shutil.ignore_patterns(".godot"))
            for script, marker in (("spatial", "SPATIAL OK"), ("atol_storm", "DESCARGAS OK")):
                with self.subTest(script=script):
                    out = subprocess.check_output(
                        [GODOT, "--headless", "--path", project, "--quit-after", "6",
                         "-s", ROOT / "tests" / (script + ".gd")],
                        env=dict(os.environ, C3D_ROOT=str(ROOT)), text=True, stderr=subprocess.STDOUT, timeout=10)
                    self.assertIn(marker, out)
                    self.assertNotIn("ERROR", out)

    def test_astar(self):
        self.native_test(compile_scene([OBJ]), """
int main() {
    GDAStar graph{};
    assert(graph.get_closest_point({}) == -1);
    graph.add_point(0, {0,0,0});
    graph.add_point(1, {0,0,3});
    graph.add_point(2, {2,0,0});
    graph.add_point(3, {1,0,1});
    graph.add_point(31, {8,0,3});
    graph.connect_points(0, 1);
    graph.connect_points(1, 2);
    graph.connect_points(0, 3);
    graph.connect_points(3, 2);
    graph.connect_points(31, 2, false);
    auto via = graph.get_point_path(0, 2);
    assert(via.size() == 3 && via.at(1).x == 1 && via.at(-1).x == 2);
    assert(graph.get_point_path(0, 31).is_empty());
    assert(graph.get_point_path(31, 0).size() == 4);
    assert(graph.get_point_path(2, 2).size() == 1);
    assert(graph.get_closest_point({1,0,0}) == 0);
}
""")

    def test_limits(self):
        for surface in [dict(TRIANGLE, indices=[0, 1, 3]), dict(TRIANGLE, points=[[16, 0, 0]] * 3),
                        dict(TRIANGLE, points=[[0, 0, 0]] * 2049)]:
            with self.assertRaises(ValueError):
                convert(dict(OBJ, surfaces=[surface]))
        with tempfile.TemporaryDirectory() as tmp:
            for objects in [[], [OBJ] * 25, [dict(OBJ, at=[128, 0, 0])]]:
                with self.assertRaises(ValueError):
                    package(dict(objects=objects, lights=[], cameras=[CAMERA]), Path(tmp))

    def test_subset(self):
        script = dict(file="res://test.gd", params={"rate": 3.5},
                      source="extends MeshInstance3D\n@export var rate: float = 1.0\n"
                             "func _process(dt: float) -> void:\n    position.x += rate * dt")
        code = compile_script(dict(script=script), 1)
        self.assertIn("o.pos.y -=", code)
        self.assertIn("3.5f", code)
        self.assertNotIn("rate", code)
        for expr in ["get_tree().quit()", "1 / 2", "unknown + 1"]:
            bad = dict(script, source=script["source"].replace("rate * dt", expr))
            with self.assertRaisesRegex(ValueError, "test.gd:4:"):
                compile_script(dict(script=bad), 1)

    def test_node_errors(self):
        def mesh(name, source):
            return dict(path="Root/" + name, script=dict(file=name + ".gd", params={}, source=source))

        sender = '@onready var alvo = $"../B"\nfunc start() -> void:\n    alvo.run(1.0)'
        receiver = '@onready var alvo = get_node("../A")\nfunc run(x: float) -> void:\n    alvo.start()'
        for change, message in [
            (sender, "recursao"),
            (sender.replace("../B", "../Ausente"), "A.gd:1: no ausente"),
            (sender.replace("run", "ausente"), "A.gd:3: funcao desconhecida"),
            (sender.replace("1.0", ""), "A.gd:3: run requer"),
            (sender.replace("1.0", "true"), "A.gd:3: esperado float"),
            (sender.replace("1.0", "get_tree()"), "A.gd:3: funcao desconhecida"),
            ("func teste() -> bool:\n    if true:\n        return false", "falta return"),
            ("func teste() -> int:\n    position.y += 1\n    return 0", "nao alteram a cena"),
            ("func teste():\n    while true:\n        teste()", "A.gd:2: instrucao"),
        ]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                compile_scene([mesh("A", change), mesh("B", receiver)])

    def test_state(self):
        # Mesmo script em duas malhas, duas arenas e reinicio da primeira.
        source = """extends MeshInstance3D
@export var ativo: bool = false
@export var limite: int = 1
const PASSO := 0.5
var contagem: int

func _ready() -> void:
    contagem = 1
    visible = false

func peso(n: int) -> float:
    if n < limite:
        return PASSO
    elif n == limite:
        return 2.0
    else:
        return 4.0

func _process(_dt: float) -> void:
    if ativo or contagem == 1:
        position.y += peso(contagem)
    contagem += 1
    visible = not visible
"""
        objects = [dict(script=dict(source=source, file="a.gd", params=dict(ativo=active, limite=n)))
                   for active, n in [(True, 2.0), (False, 1)]]
        self.native_test(compile_scene(objects), """
int main() {
    Host a(8, 8), b(8, 8);
    auto step = [](Host& h, float first, float second) {
        assert(core_step(h.memory.data(), 20, 0));
        const auto& s = state(h.memory.data());
        assert(s.object[0].pos.z == first && s.object[1].pos.z == second);
        assert(s.slotVisible(0) == (first != 2.5f));
    };
    step(a, 0.5f, 2);
    step(a, 2.5f, 2);
    step(b, 0.5f, 2);
    step(a, 6.5f, 2);
    a.set(SetReset, 0);
    for (auto& o : state(a.memory.data()).object) o.pos = {};
    step(a, 0.5f, 2);
    step(b, 2.5f, 2);
}
""")

    def test_events(self):
        # Duas areas, uma excluida pela mascara. Timer periodico reiniciado ao entrar.
        actor = dict(path="Root/P", radius=0.25, height=1.5)
        mesh = dict(OBJ, path="Root/D", script=dict(file="d.gd", params={}, templates={"model": OBJ}, source="""
extends MeshInstance3D
@export var model: PackedScene
@onready var clock: Timer = $Timer
@onready var player: Node3D = $"../P"
var effect: MeshInstance3D
signal step(delta: Vector3)

func enter(body: Node3D) -> void:
    if body != player:
        return
    effect = model.instantiate()
    add_child(effect)
    effect.position = Vector3(1, 2, 3)
    clock.start(0.04)

func tick() -> void:
    step.emit(Vector3(0, 2, 0).normalized())

func move(delta: Vector3) -> void:
    position += delta

func leave(_body: Node3D) -> void:
    clock.stop()
    effect.queue_free()
"""))
        area = dict(path="Root/A", enabled=True, center=[0, 1, 0], half=[0.5, 0.3, 0.5])
        timer = dict(path="Root/D/Timer", wait=0.2, once=False, auto=False)
        links = [dict(source=src, signal=sig, target="Root/D", method=fn) for src, sig, fn in [
            ("Root/A", "body_entered", "enter"), ("Root/A", "body_exited", "leave"),
            ("Root/Disabled", "body_entered", "leave"), ("Root/D/Timer", "timeout", "tick"),
            ("Root/D", "step", "move")]]
        events = dict(links=links, timers=[timer], areas=[area, dict(area, path="Root/Disabled", enabled=False)])
        instances = []
        code = compile_scene([actor, mesh], events, instances)
        self.assertEqual(instances, [OBJ])
        self.native_test(code, """
int main() {
    Host host(8, 8);
    auto& s = state(host.memory.data());
    auto step = [&](float x, bool visible, float y) {
        s.object[0].pos.y = -x;
        assert(core_step(host.memory.data(), 20, 0));
        assert(s.slotVisible(2) == visible && s.object[1].pos.z == y);
        if (visible) {
            auto p = s.object[2].pos;
            assert(p.x == -3 && p.y == -1 && p.z == y + 2);
        }
    };
    step(1, false, 0);
    step(0, true, 0);
    step(0, true, 1);
    step(0, true, 1);
    step(0, true, 2);
    step(1, false, 2);
    step(1, false, 2);
    step(0, true, 2);
    step(0, true, 3);
    assert(GDVector{}.normalized().length_squared() == 0);
}
""")
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "incluindo instancias"):
            package(dict(objects=[dict(OBJ, **actor), mesh] + [OBJ] * 22,
                         events=events, lights=[], cameras=[CAMERA]), Path(tmp))
        for method, msg in [("tick", "assinatura"), ("missing", "indisponivel")]:
            with self.assertRaisesRegex(ValueError, msg):
                compile_scene([actor, mesh], dict(events, links=[dict(links[-1], method=method)]))
        cycle = dict(mesh, script=dict(mesh["script"], source=mesh["script"]["source"].replace(
            "position += delta", "step.emit(delta)")))
        with self.assertRaisesRegex(ValueError, "recursao"):
            compile_scene([actor, cycle], events)
        with self.assertRaisesRegex(ValueError, "esperado Vector3"):
            compile_scene([actor, dict(mesh, script=dict(mesh["script"], source=mesh["script"]["source"].replace(
                "Vector3(1, 2, 3)", "Vector2.ZERO")))], events)

    def test_controller_loops(self):
        source = """extends Area3D
@onready var target: MeshInstance3D = $Target
func _ready() -> void:
    var sum := 0
    for i in range(6, 0, -1):
        if i == 5:
            continue
        if i == 3:
            break
        sum += i
    var v := Vector2.ZERO
    for j in 2:
        v.x += j
    target.visible = sum == 10 and v == Vector2.RIGHT

func _process(_dt: float) -> void:
    var k := Input.get_action_strength("right") if Input.is_action_pressed("right") else 0.0
    if k > 0.5:
        target.hide()
"""
        def compile_area(code):
            area = dict(path="A", controller="Area3D", script=dict(file="area.gd", params={}, source=code))
            return compile_scene([dict(OBJ, path="A/Target")], dict(controllers=[area], actions={"right": "right"}))
        self.native_test(compile_area(source), """
int main() {
    Host h(8, 8);
    auto* mem = h.memory.data();
    state(mem).visibleMask = 0;
    assert(core_step(mem, 20, 0) && state(mem).slotVisible(0));
    assert(core_step(mem, 20, 32767) && !state(mem).slotVisible(0));
}
""")
        for expr in ["range(0, 5, 0)", "range(1025)", "range(sum)"]:
            with self.assertRaisesRegex(ValueError, "area.gd:5:"):
                compile_area(source.replace("range(6, 0, -1)", expr))

    def test_contacts(self):
        actor = dict(path="Root/P", radius=0.25, height=0.5, at=[0, 0, 0], mask=2,
                     script=dict(file="p.gd", params={}, source="""
extends CharacterBody3D
func _physics_process(_dt: float) -> void:
    velocity.x = 4.0
    velocity.z = 0.0
    move_and_slide()
"""))
        # O corpo parado nao precisa de script. Variar mascara e separacao vertical.
        other = dict(path="Root/B", radius=0.25, height=0.5, at=[0, -1, 0], layer=2)
        for body, limit in [(other, 0.5), (dict(other, layer=4), 1.6), (dict(other, at=[0, -1, 2]), 1.6)]:
            self.native_test(compile_scene([actor, body]), """
int main() {
    Host host(8, 8);
    auto& s = state(host.memory.data());
    s.object[0].pos = {0, 0, 0};
    s.object[1].pos = {0, -1, 0};
    for (int i=0; i<2; ++i) assert(core_step(host.memory.data(), 200, 0));
    assert(c3d::size(s.object[0].pos.y + %sf) < 0.01f);
}
""" % limit)

    def test_presentation(self):
        clip = dict(path="Som", rate=22050, channels=2, gain=0.5,
                    pcm=base64.b64encode(bytes([0, 8, 0, 252]) * 220).decode())
        with tempfile.TemporaryDirectory() as tmp:
            names = sounds([clip, clip], Path(tmp), {})
            self.assertEqual(names, ["sfx0.wav"] * 2)
            with wave.open(str(Path(tmp) / names[0])) as wav:
                self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getnframes()), (44100, 2, 440))
                self.assertEqual(wav.readframes(1), bytes([0, 4, 0, 254]))
            with self.assertRaisesRegex(ValueError, "250 ms"):
                sounds([dict(clip, pcm=base64.b64encode(bytes(22052)))], Path(tmp), {})
        label = dict(path="Aviso", kind="Label", color=0xffffffff, rect=[0, 0, 120, 60],
                     size=16, align=0, valign=1, text="Olá")
        for bad in [dict(label, text="a\nb"), dict(label, color=0), dict(label, rect=[0, 0, 1025, 1])]:
            with self.assertRaises(ValueError):
                hud_code([bad])
        with self.assertRaisesRegex(ValueError, "destino exportado"):
            compile_script(dict(script=dict(file="x.gd", params={},
                source='func _ready():\n    get_tree().change_scene_to_file("res://ausente.tscn")')), 0)

    def test_moving_hud(self):
        box = dict(path="HUD/Marker", kind="ColorRect", color=0xffffffff,
                   visible=True, rect=[14, 9, 17, 12], origin=[10, 8], position=[4, 1])
        source = """extends MeshInstance3D
@onready var marker: ColorRect = $"../HUD/Marker"
func _process(_delta: float) -> void:
    marker.position = marker.position + Vector2(-1, 2)
"""
        obj = dict(OBJ, script=dict(file="map.gd", params={}, source=source))
        code = compile_scene([obj], dict(hud=[box]))
        self.assertIn("vars.hudPos0, 10.0f, 8.0f", " ".join(hud_code([box])))
        with self.assertRaisesRegex(ValueError, "sem filhos"):
            hud_code([box, dict(box, path="HUD/Marker/Child")])
        self.native_test(code, """
int main() {
    Host host(1024, 600);
    assert(core_step(host.memory.data(), 20, 0));
    auto& pos = state(host.memory.data()).scripts.hudPos0;
    assert(pos.x == 3 && pos.y == 3);
    std::vector<uint16_t> pixels(1024*600 + 2, 0);
    CelerScreen screen{};
    screen.px = pixels.data()+1;
    screen.stride = 1024;
    gdMovingBox(screen, {-12, -10, 0}, 10, 8, 3, 3, 1, [](int,int,int,int){});
    gdMovingBox(screen, {1023, 599, 0}, 0, 0, 3, 3, 1, [](int,int,int,int){});
    gdMovingBox(screen, {1e30f, 0, 0}, 0, 0, 3, 3, 1, [](int,int,int,int){});
    for (int i = 0; i < int(pixels.size()); ++i)
        assert(pixels[i] == (i == 1 || i == 1024*600));
}
""")

    def native_test(self, code, body):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "behaviors.inc").write_text(code)
            (path / "test.cpp").write_text("""
#define C3D_PREVIEW
#include "platforms/godot/core.cpp"
#include <cassert>
""" + body)
            subprocess.run(["c++", "-std=c++17", "-I", ROOT, "-I", path, path / "test.cpp",
                            "-o", path / "run"], check=True)
            subprocess.run([path / "run"], check=True, cwd=path)

    @unittest.skipUnless(GODOT, "Godot opcional")
    def test_fixed_gamepad(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"project.godot").write_text("config_version=5\n")
            shutil.copyfile(ROOT/"platforms/godot/addons/c3d_fixed/gamepad.gd",path/"gamepad.gd")
            shutil.copyfile(ROOT/"tests/gamepad.gd",path/"run.gd")
            run = subprocess.run([GODOT,"--headless","--path",path,"-s","run.gd","--quit-after","5"],
                                 stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=20)
            self.assertEqual(run.returncode,0,run.stdout)
            self.assertNotIn("ERROR:",run.stdout)
            self.assertIn("OK: gamepad",run.stdout)

    @unittest.skipUnless(GODOT, "Godot opcional")
    def test_scene(self):
        from PIL import Image
        version = subprocess.check_output([GODOT, "--version"], text=True).split(".")
        if tuple(map(int, version[:2])) < (4, 7):
            self.skipTest("Use Godot 4.7+")
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(ROOT / "examples/godot", project, ignore=shutil.ignore_patterns(".godot"))
            cmd = [sys.executable, ROOT / "tests/render_trace.py", project]
            env = dict(os.environ, C3D_ROOT=str(ROOT), PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])

            env.pop("C3D_TOUCH_TRACE", None)

            def run(*args):
                return subprocess.run(cmd + list(args), text=True, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, timeout=30)

            scene = project / "farol.tscn"
            scene.write_text(scene.read_text().replace('name="Farol"', 'name="TesteFarol"'))
            result = run()
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("ERROR", result.stdout)
            self.assertIn(" 0 descartes", result.stdout)
            with Image.open(ROOT / "build/godot/TesteFarol.png") as frame:
                self.assertEqual(frame.size, (1024, 600))
                # Faixa vermelha e lanterna amarela, com hierarquia e camera da cena.
                r, g, b = frame.getpixel((550, 250))
                self.assertGreater(r, 2 * max(g, b))
                r, g, b = frame.getpixel((550, 115))
                self.assertGreater(min(r, g), 2 * b)
            scene.write_text(scene.read_text().replace("current = true", "projection = 1"))
            result = run()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("use perspectiva", result.stdout)

            for script in ("path_follow.gd", "docas.gd"):
                args = ["--", "--fixture"] if script == "path_follow.gd" else []
                checked = subprocess.run([GODOT, "--headless", "--path", project, "-s", ROOT / "tests" / script, *args],
                                         env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
                self.assertEqual(checked.returncode, 0, checked.stdout)
                self.assertNotIn("ERROR", checked.stdout)
            # Percorrer a curva no nucleo nativo e retornar ao quadro inicial.
            frames = []
            for ms in (0, 1000, 2000):
                result = run("res://trilho.tscn", "--ms", str(ms))
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertNotIn("ERROR", result.stdout)
                frames.append((ROOT / "build/godot/Trilho.png").read_bytes())
            self.assertNotEqual(frames[0], frames[1])
            self.assertEqual(frames[0], frames[2])

            # Grade, cores por instancia, limites e remapeamento de referencias.
            docas = project / "docas.tscn"
            docas.write_text(docas.read_text().replace('name="Docas"', 'name="TesteDocas"'))
            def joints(output, tag, key):
                lines = [line.split() for line in output.splitlines() if line.startswith(tag + " ")]
                return {int(j): tuple(map(float, xyz)) for _, index, j, *xyz in lines if int(index) == key}

            env["C3D_TRACE_JOINTS"] = "1"
            env["C3D_VERIFY_LAYER"] = "1"
            env.pop("C3D_NO_LIGHT_CACHE", None)
            result = run("res://docas.tscn")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("ERROR", result.stdout)
            self.assertIn("172 pecas fixas em 7 grupos", result.stdout)
            self.assertIn("fundo com profundidade em cache", result.stdout)
            # A ordem de empates no z-buffer pode mudar na borda da agua.
            diff = re.search(r"C3D_LAYER 100 (\d+)", result.stdout)
            self.assertIsNotNone(diff, result.stdout)
            self.assertLessEqual(int(diff[1]), 32)
            self.assertIn(" 0 descartes", result.stdout)
            frame = ROOT / "build/godot/TesteDocas.png"
            del env["C3D_VERIFY_LAYER"]
            cached = frame.read_bytes()
            env["C3D_NO_LIGHT_CACHE"] = "1"
            result = run("res://docas.tscn")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(cached, frame.read_bytes())
            del env["C3D_NO_LIGHT_CACHE"]
            later = run("res://docas.tscn", "--ms", "800")
            self.assertEqual(later.returncode, 0, later.stdout)
            self.assertIn(" 0 descartes", later.stdout)
            self.assertNotEqual(cached, frame.read_bytes())
            for ms, output in [(0, result.stdout), (800, later.stdout)]:
                ref = joints(checked.stdout, "REF_JOINT", ms)
                actual = joints(output, "C3D_JOINT", 1)
                self.assertEqual(len(actual), 5)
                for j in range(5):
                    for got, expected in zip(actual[j], ref[j]):
                        self.assertAlmostEqual(got, expected, delta=0.005)
            for slot, n in [(2,24),(3,5),(4,19)]:
                before = joints(result.stdout, "C3D_JOINT", slot)
                after = joints(later.stdout, "C3D_JOINT", slot)
                self.assertEqual(len(before), n)
                self.assertEqual(before[0], after[0])
                self.assertNotEqual(before[1], after[1])
            del env["C3D_TRACE_JOINTS"]

            # Importacao real do GLB com PNG embutido, callback e colisor do Patio.
            patio = project / "patio.tscn"
            patio.write_text(patio.read_text().replace('name="Patio"', 'name="TestePatio"'))
            result = run("res://patio.tscn")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--import", result.stdout)
            subprocess.run([GODOT, "--headless", "--path", project, "--import"],
                           env=env, check=True, timeout=45, stdout=subprocess.PIPE)
            trace = project / "drag.json"
            trace.write_text(json.dumps([[200, 300]] + [[300, 300]] * 65 + [[300, 200]] * 13))
            env["C3D_TOUCH_TRACE"] = str(trace)
            result = run("res://patio.tscn")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("ERROR", result.stdout)
            self.assertRegex(result.stdout, r"texturizados=[1-9]\d* fallback=0")
            self.assertIn(" 0 descartes", result.stdout)
            with Image.open(ROOT / "build/godot/TestePatio.png") as frame:
                # O piloto parou na caixa e deslizou para cima. A velocidade vem do Inspector.
                r, g, b = frame.getpixel((440, 320))
                self.assertGreater(r, 2 * max(g, b))
                r, g, b = frame.getpixel((220, 355))
                self.assertLess(r, b)
                # O rotor saiu da horizontal e o marcador subiu pelo AnimationPlayer.
                self.assertGreater(frame.getpixel((318, 116))[0], 180)
                self.assertGreater(frame.getpixel((770, 140))[0], 180)

            # Desvio das caixas e permanencia no destino. Compare com a fisica do Godot a 50 Hz.
            route = [[200, 300]] + [[300, 300]] * 55 + [[300, 200]] * 24 + [[200, 200]] * 33
            route += [[300, 300]] * 71 + [[200, 300]] * 21
            env["C3D_TRACE_STATE"] = "1"

            def replay(points, name):
                trace.write_text(json.dumps(points))
                engine = subprocess.run([GODOT, "--headless", "--fixed-fps", "50", "--path", project,
                                         "--script", ROOT / "tests/patio.gd"], text=True, timeout=15, env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
                self.assertNotIn("ERROR", engine.stdout)
                ref = json.loads(next(line.split(" ", 1)[1] for line in engine.stdout.splitlines()
                                      if line.startswith(name + " ")))
                result = run("res://patio.tscn")
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertNotIn("ERROR", result.stdout)
                self.assertIn(" 0 descartes", result.stdout)
                slots = {}
                for line in result.stdout.splitlines():
                    if line.startswith("C3D_SLOT "):
                        _, slot, x, z, yaw, visible, y = line.split()
                        slots[int(slot)] = (float(x), float(z), float(yaw), visible == "1", float(y))
                return ref, slots, result.stdout

            for waiting in (0, 66):
                ref, slots, log = replay(route + [[200, 300]] * waiting, "PATIO")
                self.assertEqual(log.count("C3D_AUDIO 0 1"), 1)
                self.assertEqual(ref[2:6], [True, False, True, True])
                self.assertAlmostEqual(ref[6], 0 if waiting else 0.94, delta=0.05)
                self.assertEqual(ref[8:10], [not waiting, 1 if waiting else 6])
                for coord in (0, 1):
                    self.assertAlmostEqual(slots[13][coord], ref[coord], delta=0.04)
                self.assertEqual([slots[i][3] for i in [15, 18, 17]], ref[3:6])
                self.assertAlmostEqual(slots[16][2], ref[7], delta=0.2)
                self.assertAlmostEqual(slots[19][0], ref[11], delta=0.08)
                self.assertEqual(ref[12], "A caminho do cais")
                self.assertEqual(slots[20][3], ref[8])
                if not waiting:
                    self.assertAlmostEqual(slots[20][4] - slots[14][4], ref[10], delta=0.05)
                with Image.open(ROOT / "build/godot/TestePatio.png") as frame:
                    r, g, b = frame.getpixel((754, 148))
                    self.assertGreater(g, 1.5 * max(r, b))

            # O mesmo arraste cruza as duas cenas e volta. A camera acompanha o piloto no Cais.
            pier = route + [[200, 300]] * 145
            for frames, message in [(0, "Cruze a faixa verde"), (95, "Entrega concluída!")]:
                ref, slots, log = replay(pier + [[200, 200]] * frames, "CAIS")
                view = next(line.split() for line in log.splitlines() if line.startswith("C3D_SCENE "))
                self.assertEqual(view[1], "1")
                self.assertAlmostEqual(slots[0][1], ref[0], delta=0.05)
                self.assertAlmostEqual(float(view[4]), ref[1], delta=0.05)
                self.assertAlmostEqual(float(view[4]) - slots[0][1], 4.9, delta=0.005)
                self.assertEqual(ref[2], message)
                self.assertEqual(log.count("C3D_AUDIO 1 1"), int(frames > 0))
                with Image.open(ROOT / "build/godot/TestePatio.png") as frame:
                    text = frame.crop((680, 22, 1000, 70)).tobytes()
                    if not frames:
                        initial = text
                    else:
                        self.assertNotEqual(text, initial)
            ref, slots, log = replay(pier + [[200, 200]] * 95 + [[200, 300]] * 125, "PATIO")
            self.assertIn("C3D_SCENE 0 ", log)
            self.assertEqual(log.count("C3D_AUDIO "), 2)
            self.assertEqual(ref[12], "Alcance o sinal amarelo")
            self.assertEqual([slots[i][3] for i in (15, 18, 17, 20)], [True, False, False, False])
            for coord in (0, 1):
                self.assertAlmostEqual(slots[13][coord], ref[coord], delta=0.005)


if __name__ == "__main__":
    unittest.main()
