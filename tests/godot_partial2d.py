"""Desenho parcial por regiões sem física 2D: nós movidos por script no modo retido.

Sem física o perfil 2D ES5 fica no modo retido. Antes, qualquer Sprite2D movido
por script refazia o layout e redesenhava a tela inteira. Agora Sprite2D e
TileMapLayer sem filhos desenháveis repintam só a região antiga e a nova, como
os controles já faziam ao mudar de texto ou estado.

O Godot headless extrai a cena (fixtures/partial2d); o app exportado roda no
Node sobre três telas sintéticas com framebuffer persistente: o redesenho
integral, o modo retido da placa com copySprite e com setClip/pushSprite. O
teste compara os três pixel a pixel, quadro a quadro, e confere os pixels
pintados em cada fase do roteiro (fixtures/partial2d/main.gd), com a atribuição
completa de position e com a escrita por eixo, que não passa pelo setter. Testes
sem Godot cobrem o tradutor e os casos que continuam caindo no desenho integral.
"""

import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build2d, rules, script2d  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/partial2d"
DRIVER = ROOT / "tests/partial2d_driver.js"
GODOT = os.environ.get("GODOT", "godot")
STEPS = 130
# Fases do roteiro, em quadros do _process (frame 1 é o desenho inicial).
REST = ((2, 10), (41, 50), (101, 110), (121, 130))
ONE_SPRITE = (12, 40)
TWO_SPRITES = (52, 60)
LABEL = 66
TILES = (72, 80)
RIGHT_EDGE = (82, 100)
LEFT_EDGE = (112, 120)


def phase(out, name, span):
    """Média de pixels por quadro de uma vista numa fase (span inclusive)."""
    a, b = span
    return sum(out["areas"][name][a - 1 : b]) / (b - a + 1)


@unittest.skipUnless(shutil.which(GODOT) and shutil.which("node"), "Godot ou Node ausente")
class Partial2DTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.project = Path(cls.tmp.name) / "project"
        shutil.copytree(FIXTURE, cls.project, ignore=shutil.ignore_patterns(".godot"))
        # Folha 4 x 1 de quadros de 16 px, um tom por quadro com um furo transparente.
        sheet = Image.new("RGBA", (64, 16), (0, 0, 0, 0))
        for i, color in enumerate([(220, 40, 40, 255), (40, 200, 60, 255), (40, 80, 220, 255), (230, 210, 50, 255)]):
            sheet.paste(color, (16 * i, 0, 16 * i + 16, 16))
            sheet.paste((0, 0, 0, 0), (16 * i + 6, 6, 16 * i + 10, 10))
        sheet.save(cls.project / "sheet.png")
        tiles = Image.new("RGB", (32, 16))
        tiles.paste((200, 40, 40), (0, 0, 16, 16))
        tiles.paste((40, 80, 220), (16, 0, 32, 16))
        tiles.save(cls.project / "tiles.png")
        bg = Image.new("RGB", (32, 32), (70, 130, 90))
        for k in range(0, 32, 8):
            bg.paste((240, 230, 200), (k, 0, k + 3, 32))
        bg.save(cls.project / "bg.png")
        proc = subprocess.run([GODOT, "--headless", "--path", cls.project, "--import"], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stdout[-2000:]

    def extract(self, scene):
        canvas = Path(self.tmp.name) / f"{scene}.json"
        proc = subprocess.run([GODOT, "--headless", "--path", self.project, "-s", ROOT / "platforms/godot/scene2d.gd", "--",
                               f"res://{scene}.tscn", canvas], capture_output=True, text=True, timeout=180)
        self.assertNotIn("ERROR:", proc.stdout, proc.stdout[-2000:])
        self.assertTrue(canvas.is_file(), proc.stdout[-2000:])
        data = json.loads(canvas.read_text())
        self.assertEqual(data.get("errors", []), [], data.get("errors"))
        return data

    def build(self, data):
        out = {}

        def preview(app, data, ms, dest):
            with tempfile.TemporaryDirectory() as tmp:
                for name in ("tree.js", "draw.js", "scenes.js"):
                    shutil.copy2(app / name, tmp)
                shutil.copy2(DRIVER, tmp)
                result = subprocess.run(["node", "--single-threaded", Path(tmp) / "partial2d_driver.js", tmp, str(STEPS)],
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr[-2000:])
                out.update(json.loads(result.stdout))

        args = argparse.Namespace(project=self.project, scene="res://main.tscn", native_app=False, gdnc=None, godot=GODOT,
                                  ms=200, store_zip=False, s31_zip=None, check=False, preview=True, deploy=None)
        # O Node 24 deste host derruba o lint por sinal (defeito do V8, não do app).
        # Erro de sintaxe ES5 continua falhando o teste.
        real_node = build2d.node

        def lint_only_once(cmd, timeout=30, **kwargs):
            try:
                return real_node(cmd, timeout=timeout, **kwargs)
            except subprocess.CalledProcessError as exc:
                if exc.returncode > 0:
                    raise
                print("C3D: lint ignorado: o Node encerrou por sinal.")

        with mock.patch.object(build2d, "preview", preview), mock.patch.object(build2d, "node", lint_only_once), \
                contextlib.redirect_stdout(io.StringIO()):
            build2d.build(data, args)
        return out

    def check_retained(self, out, tiles=False):
        """Os três framebuffers coincidem e o retido pinta só as regiões sujas."""
        self.assertEqual(out["mode"], "retained")
        self.assertIsNone(out["diverged"], out["diverged"])
        self.assertEqual(len(out["frames"]), STEPS)
        # O roteiro rodou até o fim: Hero saiu pela direita e voltou pela esquerda, Foe subiu, Label mudou.
        self.assertEqual(out["sample"]["frame"], STEPS)
        self.assertEqual(out["sample"]["score"], "SCORE 7")
        self.assertEqual(out["sample"]["hero"], [24.0, 60.0])
        # O Foe sobe por eixo e recebe um valor por eixo no quadro 60.
        self.assertEqual(out["sample"]["foe"], [302.0, 28.0])
        partial, full = out["areas"]["partial"], out["areas"]["full"]
        # O primeiro quadro é o desenho inicial completo.
        self.assertEqual(partial[0], full[0])
        # Em repouso nada se pinta; o Label mudando pinta uma vez e depois nada.
        for a, b in REST:
            self.assertEqual(max(partial[a - 1 : b]), 0, f"repouso {a}-{b}")
        self.assertEqual(max(partial[60:65] + partial[66:70]), 0)
        # As duas variantes da placa pintam a mesma área.
        self.assertEqual(partial, out["areas"]["noCopy"])
        # Um sprite andando: uma região por quadro, 1% da tela integral.
        one = phase(out, "partial", ONE_SPRITE)
        self.assertLess(one, phase(out, "full", ONE_SPRITE) * 0.02, one)
        self.assertEqual(min(out["clips"][a - 1] for a in range(*ONE_SPRITE)), 1)
        # Dois sprites distantes no mesmo quadro: duas regiões, não uma tela.
        two = phase(out, "partial", TWO_SPRITES)
        self.assertLess(two, phase(out, "full", TWO_SPRITES) * 0.03, two)
        self.assertEqual(max(out["clips"][a - 1] for a in range(TWO_SPRITES[0], TWO_SPRITES[1] + 1)), 2)
        # O Label mudando de texto continua repintando só a própria região.
        label = partial[LABEL - 1]
        self.assertTrue(0 < label < full[LABEL - 1] * 0.25, label)
        # Sprite cortado pela borda direita: a área cai até zero e nada mais se pinta depois de sair.
        right = partial[RIGHT_EDGE[0] - 1 : RIGHT_EDGE[1]]
        self.assertTrue(0 < min(a for a in right if a) < one / 2 and max(right) < phase(out, "full", RIGHT_EDGE) * 0.02, right)
        self.assertEqual(right[-4:], [0, 0, 0, 0], right)
        # Pela esquerda: nada enquanto está fora da tela, depois só a parte visível.
        left = partial[LEFT_EDGE[0] - 1 : LEFT_EDGE[1]]
        self.assertEqual(left[0], 0, left)
        self.assertTrue(max(left) < phase(out, "full", LEFT_EDGE) * 0.02 and left[-1] > 0, left)
        if tiles:
            # TileMapLayer andando: a região da camada, não a tela.
            moving = phase(out, "partial", TILES)
            self.assertLess(moving, phase(out, "full", TILES) * 0.15, moving)
            self.assertEqual(max(out["clips"][a - 1] for a in range(TILES[0], TILES[1] + 1)), 1)
        else:
            self.assertIsNone(out["sample"]["tiles"])
        # No total, o retido pinta uma fração do integral.
        self.assertLess(out["totals"]["partial"], out["totals"]["full"] * (0.03 if tiles else 0.02),
                        f'{out["totals"]["partial"]} de {out["totals"]["full"]}')

    def test_retained_matches_full_frame_by_frame(self):
        """Sprites sobrepostos, cortados pela borda, sobre controles, Label e repouso."""
        data = self.extract("main")
        # Sem física 2D não há physics2d no pacote: o perfil fica no modo retido.
        self.assertNotIn("physics2d", data)
        out = self.build(data)
        self.check_retained(out)

    def test_still_camera(self):
        """Com uma Camera2D parada, a pose nova do sprite inclui o deslocamento da câmera."""
        data = self.extract("camera")
        self.assertNotIn("physics2d", data)
        out = self.build(data)
        self.check_retained(out)

    def test_tilemap_retained(self):
        """TileMapLayer movido por script no modo retido repinta só a própria região."""
        data = self.extract("tiles")
        # Na extração atual todo TileMapLayer grava physics2d; sem ele o pacote é retido.
        self.assertIn("physics2d", data)
        data.pop("physics2d")
        out = self.build(data)
        self.assertEqual(out["sample"]["tiles"], [43.0, 110.0])
        self.check_retained(out, tiles=True)

    def test_tilemap_with_physics_keeps_partial_path(self):
        """Com physics2d o pacote segue o caminho parcial existente, sem modo retido."""
        data = self.extract("tiles")
        out = self.build(data)
        self.assertEqual(out["mode"], "physics")
        self.assertIsNone(out["diverged"], out["diverged"])
        self.assertEqual(out["sample"]["tiles"], [43.0, 110.0])


class PartialRuntimeTest(unittest.TestCase):
    """Casos do runtime que o fixture não cobre, sem Godot: o que vai para a região
    e o que continua no desenho integral."""

    def run_runtime(self, scene, source, checks):
        data = dict(name="Root", scripts={"main": source}, globals={}, scenes={"scene": scene}, main="scene", aliases={},
                    textures={}, size=[320, 180], retained=True, background="000000ff", scale=1, key=0xF81F,
                    images=[[0, 0, 16, 16], [0, 0, 8, 8]])
        module = ("var module={};\n" + (ROOT / "platforms/godot/draw2d.js").read_text() + "\nvar renderer=module.exports;\n"
                  + (ROOT / "platforms/godot/tree2d.js").read_text().replace("// GENERATED", rules.RUNTIME + "\n" + script2d.compile_all(data))
                  + "\n")
        checks = "const DATA=" + json.dumps(data) + ";\n" + checks
        result = subprocess.run(["node", "--single-threaded", "-"], input=module + checks, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        return result.stdout

    def sprite(self, name, x, y, **extra):
        return dict(name=name, type="Sprite2D", position=[x, y], image=0, centered=True, **extra)

    def test_which_nodes_repaint_by_region(self):
        scene = dict(name="Root", type="Node2D", script="main", position=[0, 0], children=[
            self.sprite("Hero", 5, 6),
            dict(name="Pair", type="Sprite2D", position=[1, 1], image=0, centered=True,
                 children=[self.sprite("Tail", 2, 2)]),
            dict(name="Cam", type="Camera2D", position=[10, 20], enabled=True, center=True, camera_offset=[0, 0]),
            dict(name="Btn", type="TextureButton", position=[2, 2], size=[8, 8], texture_normal=1),
            # Sprite sob um ancestral girado: a pose global passa pela rotação do pai.
            dict(name="Pivot", type="Node2D", position=[100.5, 50.25], rotation=1.0471975511965976,
                 children=[dict(name="Arm", type="Sprite2D", position=[7, 0], image=1, centered=False)]),
        ])
        # Sem _process: o teste move os nós em JavaScript e observa o caminho de desenho.
        source = "extends Node2D\n"
        checks = r"""
const assert = require("assert").strict;
const screen = { fillRect(){}, copySprite(){}, setClip(){}, clearClip(){}, setTextSize(){}, setTextDatum(){},
    textWidth(s){ return s.length * 6; }, setTextColor(){}, drawString(){} };
const view = renderer(screen, DATA, 1), tree = module.exports(DATA, { get: (k, d) => d, set: () => true });
const scene = tree.current_scene, hero = scene.get_node("Hero"), pair = scene.get_node("Pair");
const cam = scene.get_node("Cam"), btn = scene.get_node("Btn"), arm = scene.get_node("Pivot/Arm");
let recorded = 0, repainted = [], armSlot = null;
// O draw retido grava um slot por nó visitado; o re-layout revisita a árvore.
const realDraw = view.draw, realRecord = view.draw;
view.draw = function (n, x, y, a) { recorded++; if (n === arm) armSlot = [x, y, a]; return realRecord(n, x, y, a); };
view.draw.reset = realDraw.reset;
view.draw.repaint = function (changes, pose) {
    // Nós repassados ao repaint e a pose que a árvore calculou para cada um.
    repainted = changes.map(n => [n.name].concat(pose ? pose(n) || null : null));
    return realDraw.repaint(changes, pose);
};
function step() { recorded = 0; repainted = []; view.clear(); tree.step(1 / 60, null, view.draw); view.finish(); return recorded; }
const log = [];
log.push(["layout inicial", step() > 0, repainted]);
// A câmera em (10, 20) desloca a tela em (150, 70): a pose do sprite já vem em coordenadas de tela.
hero.position = [5, 6];
log.push(["sprite folha", step(), repainted]);
pair.position = [3, 3];
log.push(["sprite com filho desenhável", step(), repainted]);
cam.position = [11, 20];
log.push(["câmera", step(), repainted]);
btn.position = [4, 4];
log.push(["TextureButton", step(), repainted]);
hero.rotation = 0.5;
log.push(["rotation", step(), repainted]);
log.push(["repouso", step(), repainted]);
arm.position = [9, 1];
log.push(["sprite sob pai girado", step(), repainted]);
// A pose repassada ao repaint é a que o visit dá ao record no próximo layout.
armSlot = null;
btn.position = [6, 6];
step();
log.push(["pose do record", armSlot]);
console.log(JSON.stringify(log));
"""
        out = json.loads(self.run_runtime(scene, source, checks))
        # [nome, nós revisitados, nós no repaint]: 0 revisitados = só a região; > 0 = layout integral.
        self.assertEqual([row[0] for row in out], ["layout inicial", "sprite folha", "sprite com filho desenhável", "câmera",
                                                   "TextureButton", "rotation", "repouso", "sprite sob pai girado", "pose do record"])
        self.assertTrue(out[0][1])
        self.assertEqual(out[1][1], 0, "sprite folha não refaz o layout")
        self.assertEqual(out[1][2], [["Hero", 155, 76, 0]], "pose do sprite com o deslocamento da câmera")
        self.assertGreater(out[2][1], 0, "sprite com filho desenhável refaz o layout")
        self.assertGreater(out[3][1], 0, "câmera refaz o layout")
        self.assertGreater(out[4][1], 0, "TextureButton refaz o layout")
        self.assertEqual(out[5][1], 0, "rotation de sprite folha não refaz o layout")
        # A câmera já está em (11, 20): o deslocamento do último layout é (149, 70).
        self.assertEqual(out[5][2], [["Hero", 154, 76, 0.5]])
        self.assertEqual(out[6][1:], [0, []], "repouso")
        # Sob um pai girado 60° em (100.5, 50.25), com a tela deslocada em (149, 70), o filho em (9, 1) cai em
        # (149 + 100.5 + 9cos60 - sin60, 70 + 50.25 + 9sin60 + cos60), sem refazer o layout.
        self.assertEqual(out[7][1], 0)
        name, px, py, angle = out[7][2][0]
        self.assertEqual((name, angle), ("Arm", 1.0471975511965976))
        self.assertAlmostEqual(px, 149 + 100.5 + 9 * 0.5 - 0.8660254037844386, places=9)
        self.assertAlmostEqual(py, 70 + 50.25 + 9 * 0.8660254037844386 + 0.5, places=9)
        self.assertEqual(out[8][1], out[7][2][0][1:], "a pose do repaint é, bit a bit, a do visit")

    def test_axis_writes_announce_the_node(self):
        """`no.position.x = v` não passa pelo setter: o tradutor avisa o runtime depois da
        atribuição, com o nó. Qualquer outra escrita em vetor segue refazendo o layout."""
        source = ("extends Sprite2D\nvar boat\nvar arr := []\nvar rows := []\n"
                  "func _process(delta: float) -> void:\n"
                  "\tposition.y = clamp(position.y + 1.0, 0.0, 10.0)\n"
                  "\tboat.position.x += delta\n"
                  "\tself.position[0] -= 1.0\n"
                  "\t$Hero.position.x = 3.0\n"
                  "\tarr[0] = 5\n"
                  "\tboat.offset.x = 1.0\n"
                  "\tboat.position[2] = 1.0\n"
                  "\trows[1] = 7\n")
        scene = dict(name="Root", script="main", children=[dict(name="Hero", type="Sprite2D")])
        data = dict(name="Root", scripts={"main": source}, globals={}, scenes={"scene": scene}, main="scene", aliases={},
                    textures={}, size=[320, 180])
        code = script2d.compile_all(data)
        self.assertIn("m.position[1]=Math.max(0.0,Math.min(10.0,gdAdd(m.position[1],1.0)));invalidateMove(m);", code)
        self.assertIn("m.boat.position[0]=gdAdd(m.boat.position[0],_delta);invalidateMove(m.boat);", code)
        self.assertIn("m.position[0]=sub(m.position[0],1.0);invalidateMove(m);", code)
        self.assertIn('m.get_node("Hero").position[0]=3.0;invalidateMove(m.get_node("Hero"));', code)
        for conservative in ("invalidateLayout();m.arr[0]=5;", "invalidateLayout();m.boat.offset[0]=1.0;",
                             "invalidateLayout();m.boat.position[2]=1.0;", "invalidateLayout();m.rows[1]=7;"):
            self.assertIn(conservative, code)
        self.assertEqual(code.count("invalidateMove("), 4)
        self.assertEqual(code.count("invalidateLayout();"), 4)

    def test_atlas_font_under_moving_sprite_falls_back_to_full(self):
        """Um Label em fonte do atlas não tem retângulo exato: sob o caminho do sprite,
        o quadro cai no desenho integral; longe dele, segue por região."""
        label = dict(name="Text", type="Label", position=[40, 40], size=[60, 20], text="ABC", font={"image": 1, "cols": 1, "rows": 1, "first": 65})
        far = dict(label, position=[200, 150])
        source = "extends Node2D\nfunc _process(_delta: float) -> void:\n\tpass\n"

        def run(label_node):
            scene = dict(name="Root", type="Node2D", script="main", position=[0, 0],
                         children=[self.sprite("Hero", 5, 6), label_node])
            checks = r"""
const screen = { rects: [], copySprite(){}, setClip(){}, clearClip(){}, setTextSize(){}, setTextDatum(){},
    textWidth(s){ return s.length * 6; }, setTextColor(){}, drawString(){},
    fillRect(x, y, w, h) { this.rects.push([x, y, w, h]); } };
const view = renderer(screen, DATA, 1), tree = module.exports(DATA, { get: (k, d) => d, set: () => true });
const hero = tree.current_scene.get_node("Hero");
function step() { screen.rects.length = 0; view.clear(); tree.step(1 / 60, null, view.draw); view.finish(); }
step();
hero.position = [45, 45];
step();
const moved = screen.rects.slice();
hero.position = [50, 50];
step();
console.log(JSON.stringify({ moved, again: screen.rects.slice() }));
"""
            return json.loads(self.run_runtime(scene, source, checks))

        # Sob o Label: fundo da tela inteira (1024 x 600 de origem) antes de tudo.
        under = run(label)
        self.assertEqual(len(under["moved"]), 1, under)
        self.assertEqual(under["moved"][0][2:], [320, 180], under)
        # Longe: só a região, com fundo do tamanho da região.
        away = run(far)
        self.assertNotEqual(away["moved"][0][2:], [320, 180], away)
        self.assertLess(away["moved"][0][2] * away["moved"][0][3], 320 * 180 / 4, away)


if __name__ == "__main__":
    unittest.main()
