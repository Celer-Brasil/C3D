"""Conversão de cenas 3D e seleção do intervalo de consultas sem hardware."""

import base64
import io
import math
import os
import subprocess
import sys
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import aot, build2d, script2d, touch_art, world  # noqa: E402
from platforms.godot.aot import cubemap, grid, spatial, ui  # noqa: E402
from platforms.godot.aot.ir import Script, immediate_rays  # noqa: E402
from platforms.godot.dynamics import build_native, lod  # noqa: E402
from tests.godot_archipel_profile import compare_frames, read_shots  # noqa: E402


class SpatialTest(unittest.TestCase):
    def test_exported_properties_keep_their_godot_types(self):
        project = object.__new__(aot.Project)
        project.scenes = {"res://game.tscn": 2}
        project.gradients = {}
        scene = {"packed_scene": "res://game.tscn"}
        self.assertEqual(project.exported_literal(scene), "resource(2)")
        self.assertEqual(project.exported_literal({"abgr": 0xffffffff}), "rgba8(4294967295u)")
        gradient = {"gradient": [[0, 0], [1, 0xffffffff]], "constant": False}
        self.assertEqual(project.exported_literal(gradient), "V{GRADIENT,0}")
        # The same key in a real GDScript Dictionary must remain a key.
        self.assertTrue(project.literal(scene, lists=True).startswith("literalList(DICT,"))
        self.assertEqual(project.exported_literal([1, 2]), "literalList(ARRAY,{integer(1),integer(2)})")
        self.assertEqual(project.exported_literal("@Vector2(1, 2)"), 'text("@Vector2(1, 2)")')

    def test_ram2_blocks_keep_the_frame_and_legacy_layout(self):
        header = bytearray(128)
        struct.pack_into("<II", header, 56, 518064, 4328976)
        header[112:116] = b"APP1"
        self.assertEqual(build_native.app_blocks(header), ())
        struct.pack_into("<4sI", header, 116, b"RAM1", 1572864)
        self.assertEqual(build_native.app_blocks(header), (3274176, 1576960))
        struct.pack_into("<4sHH", header, 116, b"RAM2", 6144, 7169)
        blocks = build_native.app_blocks(header)
        self.assertEqual(blocks, (1438912, 1576960, 1835264))
        self.assertEqual(sum(blocks), 4847040 + 4096)
        for sizes in ((0, 1), (1, 0), (65535, 65535)):
            struct.pack_into("<HH", header, 120, *sizes)
            with self.assertRaises(ValueError):
                build_native.app_blocks(header)

    def test_app_arena_is_a_single_typed_relocation_after_linked_bss(self):
        count = 1536 * 1024
        image = bytes(16) + struct.pack("<4sII", b"RAM1", count, 0)
        packed, sites, size, tag = build_native.append_app_arena(image, [(0, 0)], 16, 32, 48)
        self.assertEqual(tag, struct.pack("<4sI", b"RAM1", count))
        self.assertEqual(sites, [(0, 0), (24, 1)])
        self.assertEqual(struct.unpack_from("<I", packed, 24)[0], 128)
        self.assertEqual(32 + size, 128 + count)
        for invalid, previous in ((bytes(28), []), (packed, []), (image, [(24, 1)]),
                                  (struct.pack("<I", 128) + image[4:], [(0, 1)])):
            with self.assertRaises(ValueError):
                build_native.append_app_arena(invalid, previous, 16, 32, 48)


    def test_tire_comparison_requires_matching_motion_and_complete_samples(self):
        from tests.godot_truck_contact import compare

        def log(depth):
            return "".join(f"[CLRN] TIRES frame={i} contacts={i*2} air=0 missing=0 "
                           f"deep={int(depth>5000)} peak_um={depth} x_mm={-i}\n"
                           for i in [*range(6,95,10),94])

        with tempfile.TemporaryDirectory() as folder:
            before, after = Path(folder)/"before", Path(folder)/"after"
            before.write_text(log(10000))
            after.write_text(log(1200)*2)
            self.assertEqual(compare(before,after)["after"][94]["peak_um"],1200)
            for bad in (log(1200).replace("x_mm=-16","x_mm=-17"),
                        log(1200).replace("missing=0","missing=1"),
                        log(1200).split("frame=94")[0], log(10000)):
                after.write_text(bad)
                with self.assertRaises(ValueError):
                    compare(before,after)

    def test_probe_capture_uses_nearest_visible_triangle_and_local_axes(self):
        # Native +X faces Godot -Z. Rotate the probe to put it on local +X.
        axes = [[0,0,-1], [0,1,0], [1,0,0]]
        probe = dict(at=[0,0,0], half=[4,4,4], axes=axes, offset=[0,0,0], mask=1,
                     receivers=1, box=True, intensity=1, blend=1, interior=True, distance=5)
        scene = dict(objects=[dict(metal=[1,0,0xffffff,0])])
        def wall(distance, color, layers=1):
            surface = dict(points=[[0,-2,-2],[0,2,-2],[0,0,2]], indices=[0,1,2],
                           color=color, glow=True)
            return dict(at=[distance,0,0], layers=layers, surfaces=[surface])
        geometry = [wall(3,0xff0000), wall(2,0x00ff00), wall(1,0x0000ff,2)]
        _, raw = cubemap.bake(scene, [probe], geometry)
        n = cubemap.SIDE
        self.assertEqual(len(raw), 12*n*n)
        self.assertEqual(struct.unpack_from("<H",raw, n*n+n)[0], 0x07e0)
        self.assertFalse(any(raw[2*n*n:]))
        probe["distance"] = 1.5
        _, raw = cubemap.bake(scene, [probe], geometry)
        self.assertFalse(any(raw))

    def test_probe_texture_clamp_and_static_copies(self):
        image = Image.new("RGB",(2,1))
        image.putdata([(255,0,0),(0,0,255)])
        buf = io.BytesIO()
        image.save(buf, "PNG")
        wall = dict(points=[[0,-2,-2],[0,2,-2],[0,0,2]], indices=[0,1,2],
                    color=0xffffff, glow=True, texture=0, uv=[[1,0]]*3)
        scene = dict(objects=[dict(surfaces=[wall]), dict(metal=[1,0,0xffffff,0])],
                     textures=[base64.b64encode(buf.getvalue())])
        nodes = [dict(mesh_slot=0, position=[0,0,-1]), dict(mesh_slot=0, position=[0,0,1]),
                 dict(mesh_slot=0, position=[0,0,2], mesh_motion=True)]
        objects = list(cubemap.capture_objects(scene, nodes, [0]))
        self.assertEqual([obj.get("at") for obj in objects], [[1,0,0],[-1,0,0],None])
        probe = dict(at=[0,0,0], half=[2,2,2], axes=[[1,0,0],[0,1,0],[0,0,1]],
                     offset=[0,0,0], mask=1, receivers=1, box=True, intensity=1,
                     blend=0, interior=True, distance=0)
        n = cubemap.SIDE
        for repeat, expected in [(False,0x001f),(True,0xf800)]:
            wall["repeat"] = repeat
            _, raw = cubemap.bake(scene, [probe], objects)
            for face in [4,5]:
                self.assertEqual(struct.unpack_from("<H", raw, 2*face*n*n+n*n+n)[0], expected)

    def test_probe_sky_flip_and_interior(self):
        def face(r):
            return base64.b64encode(bytes([r,0,0])*(cubemap.SKY**2))
        axes = [[1,0,0],[0,1,0],[0,0,1]]
        sky = dict(faces=[face(i*32) for i in range(6)], gain=1, rotation=axes, flips=[-1,1,1])
        scene = dict(objects=[dict(metal=[1,0,0xffffff,0])],environment=dict(cubemap=sky))
        p = dict(at=[0,0,0], half=[1,1,1], axes=axes, offset=[0,0,0], mask=1,
                 receivers=1, box=False, intensity=1, blend=0, interior=False, distance=0)
        _, raw = cubemap.bake(scene, [p,dict(p,interior=True)], [])
        captures = raw[12*cubemap.SKY**2:]
        self.assertEqual(struct.unpack_from("<H",captures)[0], 0x2000)
        self.assertFalse(any(captures[12*cubemap.SIDE**2:]))


    def test_renderer_selection_skips_only_unreachable_calls(self):
        from platforms.godot.aot.ir import renderer_branches
        query = dict(method="RenderingServer.get_current_rendering_method",
                     base="const[1]=<RenderingServer>:RenderingServer", args="[]", target="temp[2]:String")
        compare = dict(target="temp[1]:bool", operator="==", left=query["target"],
                       right='const[2]="gl_compatibility":String')
        lines = [(0, "call_method_bind_validated", query), (0, "binary_operator", compare),
                 (0, "if", dict(condition=compare["target"])), (1, "if", dict(condition="other")),
                 (1, "shadow_filter", {}), (1, "endif", {}), (2, "else", {}),
                 (2, "other_renderers", {}), (3, "endif", {}), (4, "after", {})]
        self.assertEqual(list(renderer_branches(lines)), lines[:2]+[lines[7], lines[-1]])
        compare["operator"] = "!="
        self.assertEqual(list(renderer_branches(lines)), lines[:2]+lines[3:6]+lines[-1:])
        compare["right"] = "local[1]:String"
        self.assertEqual(list(renderer_branches(lines)), lines)

    def test_named_accessors(self):
        source = """var mood := Mood.DAY: set = set_mood # use setter
@export var power: float: get = get_power, set = update_power
var other: int
    var mood: int: set = local
var ignored: int: get = get_other
"""
        self.assertEqual(list(aot.named_accessors(source, ["mood", "power", "other"])), [
            ("mood", "set", "set_mood"), ("power", "get", "get_power"), ("power", "set", "update_power")
        ])

    def test_archipel_rgb565_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            pc, device = Path(tmp) / "pc.png", Path(tmp) / "device.png"
            Image.new("RGB", (1024, 600)).save(pc)
            frame = Image.new("RGB", (1024, 600), (7, 3, 7))
            for i, rgb in enumerate(((8, 0, 0), (0, 4, 0), (0, 0, 8), (255, 255, 255))):
                frame.putpixel((i, 0), rgb)
            frame.save(device)
            self.assertEqual(compare_frames(pc, device), 4)
            Image.new("RGB", (1024, 599)).save(device)
            with self.assertRaises(ValueError):
                compare_frames(pc, device)

    def test_archipel_shot_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shots.log"
            rows = [f"[CLRN] SHOT k={k} held=1 emitters=1 particles=4\n" for k in (18, 23, 41)]
            path.write_text("".join(rows[:2] + rows))
            self.assertEqual(read_shots(path), {k: (1, 4) for k in (18, 23, 41)})
            for invalid in (rows[0].replace("held=1", "held=0"), rows[0].replace("particles=4", "particles=17"),
                            rows[0].replace("emitters=1", "emitters=0"), rows[0][:28] + "\n", "",
                            rows[0] + rows[0].replace("particles=4", "particles=8")):
                with self.subTest(line=invalid):
                    path.write_text(invalid + "".join(rows[1:]))
                    with self.assertRaises(ValueError):
                        read_shots(path)

    def test_compact_property_chains_and_reuse(self):
        source = r"""
        #include <cassert>
        #include <stdint.h>
        constexpr int MAX_NODES=564, PROP_COUNT=129;
        struct V { int t, i; };
        int error;
        void fail(int code) { error = code; }
        #include "fields.h"
        int main() {
            Fields a{}, b{};
            const Fields &read = a;
            assert(!read[97].t && !fieldHigh);
            V *first = &a[1];
            for (int key = 1; key < PROP_COUNT; ++key) {
                a[key] = {1, key};
                b[key] = {2, 500 + key};
            }
            assert(first == &a[1] && first->i == 1);
            auto high = fieldHigh;
            for (int j = 0; j < 100; ++j) {
                a.release();
                for (int key = PROP_COUNT-1; key; --key) {
                    assert(!read[key].t && !a[key].i);
                    a[key] = {1, key};
                    assert(b[key].t == 2 && b[key].i == 500 + key);
                }
                for (int key = 1; key < PROP_COUNT; ++key) assert(read[key].i == key);
                assert(!error && !fieldFree && fieldHigh == high);
            }
            if (COMPACT_RUNTIME)
                assert(MAX_NODES * (2*PROP_COUNT - sizeof(Fields)) >
                       sizeof(fieldKey) + sizeof(fieldNext) + 100*1024);
        }
        """
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "properties"
            for mode in (0, 1):
                subprocess.run(["g++", "-std=c++17", f"-DCOMPACT_RUNTIME={mode}",
                                "-I", aot.HERE, "-x", "c++", "-", "-o", binary],
                               input=source, text=True, check=True)
                subprocess.run([binary], check=True, timeout=10)

    def test_prototype_shares_defaults_without_sharing_tree_indices(self):
        from platforms.godot.aot.prototypes import Prototypes

        p = Prototypes()
        project = SimpleNamespace(fields=["name", "visible"], literal=str,
                                  prop={"name": 1, "visible": 2}.__getitem__)
        p.add(project, 1, 0, 7, {"name": "Moeda", "visible": 1})
        p.add(project, 2, 1, 9, {"name": "Moeda", "visible": 1})
        p.add(project, 3, 0, 7, {"name": "Moeda", "visible": 0})
        self.assertEqual(p.nodes, ["{}", "{0,7,0,2}", "{1,9,0,2}", "{0,7,2,4}"])
        self.assertEqual(len(p.entries), 4)
        self.assertNotEqual(p.entries[1], p.entries[3])

    def test_signal_targets_stay_in_current_scene_and_preserve_order(self):
        project = SimpleNamespace(defs=[{"path": "."}, {"path": "B"}, {"path": "."},
                                        {"path": "A"}, {"path": "B"}],
                                  links=[(4, 2, "B", 12), (4, 1, ".", 11)])
        code = "\n".join(aot.Project.scene_links(project, 3))
        self.assertIn("{{4,2,5,12},{4,1,3,11}}", code)
        project.links.append((4, 3, "%Other", 15))
        self.assertIn('find(root,"%Other")', aot.Project.scene_links(project, 3)[-1])

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(Path, "read_text", side_effect=[
        "#define WITH_HULL_INDEX 1\n", "#define C3D_FAST_PAINT\n"
    ])
    def test_compact_before_losing_physics_index(self, _):
        overflow = build_native.AppSizeError()
        with patch.object(spatial, "_link", side_effect=[overflow, overflow, None]) as link:
            spatial.link(Path("app.cpp"), Path("."), Path("app.clrn"), bullet_kib=1152)
        self.assertEqual(
            [(c.args[5], c.kwargs["compact"]) for c in link.call_args_list],
            [(True, False), (True, True), (False, True)],
        )

    def test_spatial_metadata_storage(self):
        self.assertIn("spatialMeta[]", spatial.spatial_metadata(["{}", "{1}"]))
        rows = ["{}", "{1}", "{2}"] * 120
        code = spatial.spatial_metadata(rows)
        self.assertIn("spatialRows[]={{},{1},{2}};", code)
        self.assertIn("uint8_t spatialIndex[]={" + "0,1,2," * 119 + "0,1,2};", code)
        wide = spatial.spatial_metadata(["{%d}" % i for i in range(257)] * 2)
        self.assertIn("uint16_t spatialIndex[]", wide)
        self.assertIn(",256,0,1,", wide)

    def test_lto_requires_measured_epa_stack(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with self.assertRaises(ValueError):
                build_native.check_lto_stack(work)
            log = work / "world.elf.ltrans0.ltrans.su"
            row = "btGjkEpaPenetrationDepthSolver.cpp:23:6:calcPenDepth"
            log.write_text(row + "\t1024\tstatic\n")
            build_native.check_lto_stack(work)
            log.write_text(row + "\t4200\tstatic\n")
            with self.assertRaises(ValueError):
                build_native.check_lto_stack(work)

    @patch.dict(os.environ, {}, clear=True)
    def test_s31_block_alignment_and_bss_limit(self):
        self.assertEqual(build_native.block_size(546264, 546272, 3637712), 4184000)
        self.assertEqual(build_native.block_size(65, 0, 0), 128)
        self.assertEqual(build_native.block_size(64, 64, 4194240), 4194304)
        self.assertEqual(build_native.block_size(64, 64, 12582912 - 64), 12582912)
        with self.assertRaisesRegex(ValueError, "12 MiB em 64 B"):
            build_native.block_size(64, 64, 12582912 - 63)
        os.environ["C3D_S31_IMAGE_KIB"] = "1024"
        with self.assertRaisesRegex(ValueError, "4 MiB em 64 B"):
            build_native.block_size(64, 64, 4194241)

    @patch.dict(os.environ, {}, clear=True)
    def test_s31_distinguishes_image_and_package_budgets(self):
        limit = 512 * 1024
        full = 12 * 1024 * 1024
        self.assertEqual(build_native.check_app_size(full - 128, full), 0)
        with self.assertRaisesRegex(build_native.AppSizeError, "excede 12288 KiB em 1 B"):
            build_native.check_app_size(full + 1, full + 129)
        with self.assertRaisesRegex(build_native.AppSizeError, "excede 12 MiB em 1 B"):
            build_native.check_app_size(full - 127, full + 1)
        os.environ["C3D_S31_IMAGE_KIB"] = "512"
        self.assertEqual(build_native.check_app_size(limit, limit + 128), 0)
        self.assertEqual(build_native.check_app_size(519724, 523852), 4564)
        with self.assertRaisesRegex(build_native.AppSizeError, "excede 512 KiB em 12 B"):
            build_native.check_app_size(limit + 12, limit + 140)
        self.assertEqual(build_native.check_package_size(515544 + 45108), 487924)
        self.assertEqual(build_native.check_package_size(2 * limit), 0)
        with self.assertRaisesRegex(build_native.AppSizeError, "excede 1 MiB em 1 B"):
            build_native.check_package_size(2 * limit + 1)
        os.environ["C3D_S31_IMAGE_KIB"] = "1024"
        self.assertEqual(build_native.check_app_size(2 * limit - 128, 2 * limit), 0)
        with self.assertRaisesRegex(build_native.AppSizeError, "excede 1 MiB em 12 B"):
            build_native.check_app_size(2 * limit - 128, 2 * limit + 12)
        with self.assertRaisesRegex(build_native.AppSizeError, "excede 1024 KiB em 1 B"):
            build_native.check_app_size(2 * limit + 1, 2 * limit + 129)
        os.environ["C3D_S31_IMAGE_KIB"] = "2048"
        with self.assertRaisesRegex(ValueError, "512, 1024 ou 12288"):
            build_native.check_app_size(4, 132)

    @patch.object(Path, "read_text", return_value="#define WITH_HULL_INDEX 1\n")
    @patch.dict(os.environ, {}, clear=True)
    def test_hull_index_optional_only_on_size_overflow(self, _):
        args = (Path("app.cpp"), Path("."), Path("app.clrn"))
        with patch.object(spatial, "_link", side_effect=[build_native.AppSizeError(), None]) as link:
            spatial.link(*args, bullet_kib=1152, profile_steps=True)
            self.assertEqual([c.args[3:] for c in link.call_args_list],
                             [(1152, True, True), (1152, True, False)])
        with patch.object(spatial, "_link", side_effect=ValueError("config")) as link:
            with self.assertRaisesRegex(ValueError, "config"):
                spatial.link(*args)
            link.assert_called_once()
        os.environ["C3D_HULL_INDEX"] = "1"
        with patch.object(spatial, "_link", side_effect=build_native.AppSizeError()) as link:
            with self.assertRaises(build_native.AppSizeError):
                spatial.link(*args)
            link.assert_called_once()

    def test_four_bit_atlas_keeps_small_highlights_and_transparency(self):
        # A single white texel, much like a pin on the menu backdrop.
        image = Image.new("RGB", (1025, 1), (255, 0, 255))
        for x in range(512):
            image.putpixel((x, 0), (x % 160, 32, 16))
        image.putpixel((1024, 0), (255, 255, 255))
        png = io.BytesIO()
        image.save(png, "PNG")
        with patch.object(spatial, "packed", return_value="") as packed:
            header = spatial.atlas_block(png, 0xF81F)
        colors = list(map(int, header.split("{")[1].split("}")[0].split(",")))
        data = packed.call_args.args[1]
        self.assertEqual(len(colors), 16)
        self.assertEqual(colors.count(0xF81F), 1)
        self.assertEqual(data[256:512], bytes(256))
        self.assertEqual(colors[data[512]], 0xFFFF)

    def test_translucent_atlas_preserves_each_texture_palette(self):
        sheet = Image.new("RGB", (5, 1), (255, 0, 255))
        sheet.putpixel((0, 0), (255, 0, 0))
        sheet.putpixel((4, 0), (0, 255, 0))
        png = io.BytesIO()
        sheet.save(png, "PNG")
        with patch.object(spatial, "packed", return_value="") as packed:
            header = spatial.atlas_block(png, 0xF81F, [(0, 0, 4, 2), (8, 0, 2, 2)], .5)
        colors = list(map(int, header.split("{")[1].split("}")[0].split(",")))
        self.assertEqual(len(colors), 32)
        self.assertEqual(colors[1], 0xF800)
        self.assertEqual(colors[17], 0x07E0)
        self.assertEqual(packed.call_args.args[1], bytes([1, 0, 1]))

    def test_compact_alpha_masks_follow_the_atlas_scale(self):
        alpha = Image.new("L", (12, 4))
        alpha.paste(128, (0, 0, 4, 4))
        alpha.paste(255, (4, 0, 8, 4))
        alpha.paste(64, (8, 0, 10, 4))
        alpha.paste(192, (10, 0, 12, 4))
        rects = [(x, 0, 4, 4) for x in (0, 4, 8)]
        layers = build2d.alpha_masks(alpha, rects, (6, 2))
        self.assertEqual(layers[0], (0, 0, 2, 2, 0, 0, bytes([16])))
        self.assertNotIn(1, layers)
        self.assertEqual(layers[2], (4, 0, 2, 2, 1, 0, bytes([8, 24])))
        translucent = Image.new("RGBA", (2, 1), (255, 0, 255, 64))
        self.assertEqual(build2d.transparent_key([translucent]), 0xF81F)
        self.assertNotEqual(build2d.transparent_key([translucent], 4), 0xF81F)

    def test_opaque_compaction_keeps_last_writer_in_each_batch(self):
        red = (0, 1, 2, (255, 0, 0), 2)
        blue = (0, 1, 2, (0, 0, 255), 2)
        back = (2, 1, 0, (255, 0, 0), 2)
        other = (3, 4, 5, (255, 0, 0), 2)
        mesh = SimpleNamespace(
            faces=[red, blue, red, back, other, other], cuts=[(3, 4)], textures={}
        )
        self.assertEqual(world.compact_opaque(mesh), 2)
        self.assertEqual(mesh.cuts, [(3, 3)])
        self.assertEqual(mesh.faces, [blue, red, back, other])
        self.assertEqual(world.compact_opaque(mesh), 0)
        mesh.textures = {0: 1}
        mesh.faces.append(other)
        self.assertEqual(world.compact_opaque(mesh), 0)
        self.assertEqual(len(mesh.faces), 5)

    def test_node_capacity_counts_autoloads_and_largest_scene(self):
        data = dict(globals={"Game": "game.gd"}, scenes={"menu": {}, "lane": {"children": [{}]}})
        with patch.dict("os.environ", C3D_APP_NODES="3"):
            self.assertEqual(aot.spatial_capacity(data), 3)
        with patch.dict("os.environ", C3D_APP_NODES="2"):
            with self.assertRaisesRegex(ValueError, "lane.*3 nós"):
                aot.spatial_capacity(data)
        with patch.dict("os.environ", C3D_APP_NODES="769"):
            with self.assertRaisesRegex(ValueError, "768"):
                aot.spatial_capacity(data)

    def test_large_scene_grows_with_rigid_templates(self):
        level = {"children": [{}] * 455}
        pool = {"rigid_template": True, "shifts": [0, 1, 2], "children": [{}, {}, {}]}
        data = dict(globals={}, scenes={"level": level, "shot": pool})
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(aot.spatial_capacity(data), 468)
            large = dict(globals={}, scenes={"level": {"children": [{}] * 630}, "shot": pool})
            self.assertEqual(aot.spatial_capacity(large), 643)
            with patch.dict("os.environ", C3D_APP_RECYCLE="1"):
                self.assertEqual(aot.spatial_capacity(large), 647)
            too_many = dict(globals={}, scenes={"level": {"children": [{}]*756}, "shot": pool})
            with self.assertRaisesRegex(ValueError, "769 nós"):
                aot.spatial_capacity(too_many)
        with patch.dict("os.environ", C3D_APP_NODES="480"):
            self.assertEqual(aot.spatial_capacity(data), 480)

    def test_shared_mesh_preserves_unrelated_slots_and_owners(self):
        objects = [
            dict(path=str(i), at=[-i, 0, 0], surfaces=[{"indices": [0, 1, 2]}])
            for i in range(38)
        ]
        children = [
            dict(type="MeshInstance3D", mesh_slot=i, position=[0, 0, i])
            for i in range(38)
        ]
        # Slot 34 moves with a body. 35 belongs to a skeleton, 36 has unique
        # geometry and 37 uses an offset pivot. None may share the batch.
        children[34]["body3"] = {"meshes": [34]}
        children[35]["rig"] = {"slot": 35}
        objects[36]["surfaces"][0]["indices"].reverse()
        objects[37]["at"][0] = 0
        data = dict(renderer={"objects": objects}, scenes={"level": {"children": children}})
        spatial.group_copies(data)
        self.assertEqual(data["copy_count"], 34)
        self.assertEqual(data["copy_slots"], [0])
        self.assertEqual([n["mesh_slot"] for n in children], [0]*34 + [1, 2, 3, 4])
        self.assertEqual(children[34]["body3"]["meshes"], [1])
        self.assertEqual(children[35]["rig"]["slot"], 2)
        self.assertEqual(len(objects), 5)

    def test_single_animated_mesh_keeps_local_pivot_separate_from_static_batch(self):
        objects = [dict(path=str(i), at=[-i, 0, 0], surfaces=[]) for i in range(33)]
        children = [dict(type="MeshInstance3D", mesh_slot=i, position=[0, 0, i])
                    for i in range(33)]
        children[1]["mesh_motion"] = True
        children[3]["body3"] = {"meshes": [3]}
        data = dict(renderer={"objects": objects}, scenes={"level": {"children": children}})
        spatial.group_copies(data)
        self.assertTrue(data["moving_copies"])
        self.assertEqual(data["copy_count"], 32)
        self.assertEqual(data["copy_slots"], [0, 1])
        self.assertEqual([n["mesh_slot"] for n in children], [0, 1, 0, 2] + [0]*29)
        self.assertEqual(children[3]["body3"]["meshes"], [2])

    def test_small_scene_keeps_only_animated_mesh_in_copy_buffer(self):
        objects = [dict(path=str(i), at=[0, 0, 0], surfaces=[]) for i in range(2)]
        children = [dict(type="MeshInstance3D", mesh_slot=i, position=[0, 0, 0],
                         mesh_motion=i == 1) for i in range(2)]
        data = dict(renderer={"objects": objects}, scenes={"level": {"children": children}})
        spatial.group_copies(data)
        self.assertEqual(data["copy_slots"], [1])
        self.assertEqual(data["copy_count"], 1)

    def test_progress_layer_preserves_alpha_tint_and_offset(self):
        from platforms.godot.aot.ui import progress_layer

        png = io.BytesIO()
        image = Image.new("RGBA", (2, 1))
        image.putdata([(255, 255, 255, 255), (0, 255, 255, 0)])
        image.save(png, "PNG")
        layer = dict(png=base64.b64encode(png.getvalue()), tint="ff800080", offset=[-2, 5])
        raw = bytearray(b"!")
        self.assertEqual(progress_layer(layer, 1, raw), "{1,-2,5,2,1}")
        self.assertEqual(raw[1:4], bytes([0, 0xFC, 16]))
        self.assertEqual(raw[-1], 0)
        layer["tint"] = "ffffff00"
        self.assertEqual(progress_layer(layer, 1, raw), "{}")
        self.assertEqual(len(raw), 7)

    def test_area_guards_require_exclusive_script_checks(self):
        full = 0xFFFFFFFF
        trigger = dict(type="Area3D", links=[("body_entered", ".", "entered")])
        crate = dict(type="RigidBody3D", script="res://crate.gd")
        ball = dict(type="RigidBody3D", script="res://ball.gd")
        slots = [trigger, ball] + [crate] * 30
        ir = """func entered(body: Node3D) -> void
  L0 start_block
  L1 type_test target=temp[0]:bool source=param[3]:Node3D type=res://ball.gd
  L1 if condition=temp[0]:bool
  L1 start_block
  L2 call_self function=start_timer args=[]
  L2 end_block
  L2 endif
  L2 end_block"""

        def masks(code):
            project = SimpleNamespace(
                scripts=[Script("res://sensor.gd", code)],
                ids={"res://crate.gd": 1, "res://ball.gd": 2},
            )
            return spatial.area_masks(project, slots)

        self.assertEqual(masks(ir), [3] + [full] * 31)
        for code in [
            ir.replace("param[3]", "local[4]"),
            ir.replace("condition=temp[0]", "condition=temp[1]"),
            ir.replace("res://ball.gd", "RigidBody3D"),
            ir.replace("L2 endif", "L2 else\n  L2 endif"),
            ir.replace("L2 endif", "L2 endif\n  L3 call_self function=record args=[]"),
            ir.replace("function=start_timer", "method=Signal.connect"),
            ir.replace("function=start_timer", "function=get_overlapping_bodies"),
            ir + "\n" + ir.replace("type_test", "assign"),
        ]:
            self.assertEqual(masks(code), [full] * 32, code)
        trigger["links"].append(("body_exited", ".", "exited"))
        self.assertEqual(masks(ir), [full] * 32)
        exit_ir = ir.replace("entered", "exited").replace("ball.gd", "crate.gd")
        self.assertEqual(masks(ir + "\n" + exit_ir), [full] * 32)

    def test_grid_keeps_gaps_and_rotated_shapes(self):
        def box(x, z):
            return dict(kind=1, r=[0, 0, 0], p=[x, 0, z], half=[0.5] * 3)

        rotated = dict(box(3, 0), r=[0, 0.2, 0])
        cells = [box(x, z) for x in (0, 1) for z in (0, 1)]
        result = grid.merge_boxes(cells + [box(4, 0), rotated])
        self.assertCountEqual(
            result, [dict(box(0.5, 0.5), half=[1, 0.5, 1]), box(4, 0), rotated]
        )

    def test_grid_subdivisions_and_unequal_spans(self):
        def box(x, y=0, z=0, width=1):
            return dict(kind=1, r=[0, 0, 0], p=[x, y, z], half=[width / 2, .5, .5])

        cells = [box(x, y, z) for x in range(3) for y in range(2) for z in range(4)]
        result = grid.merge_boxes(cells, seams=True)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["cuts"], 2 | (1 << 10) | (3 << 20))
        self.assertEqual(result[0]["half"], [1.5, 1, 2])
        unequal = grid.merge_boxes([box(0), box(1.5, width=2)], seams=True)
        self.assertEqual(len(unequal), 2)
        self.assertTrue(all(item["cuts"] == 0 for item in unequal))

    def test_grid_regions_cover_negative_coordinates_and_reserve_slots(self):
        surface = dict(points=[[0, 0, 0], [1, 0, 0], [0, 1, 1]], indices=[0, 1, 2])
        cells = [dict(at=[x, 0, 0], path="grid", surfaces=[surface]) for x in (-.5, .5, 6)]
        parts = grid.regions(cells, [], 6)
        self.assertEqual(len(parts), 3)
        for batch in parts:
            for v in batch["surfaces"][0]["points"]:
                point = [a + b for a, b in zip(v, batch["at"])]
                self.assertGreaterEqual(batch["end"], 32 + math.dist(batch["center"], point))
        with self.assertRaisesRegex(ValueError, "orçamento"):
            grid.regions(cells, [dict(surfaces=[])] * 62, 6)

    def test_grid_character_detail_respects_both_batches(self):
        surface = dict(points=[[0, 0, 0], [1, 0, 0], [0, 1, 1]], indices=[0, 1, 2])
        cells = [dict(at=[0, 0, 0], path="grid", surfaces=[surface])]
        fine = [dict(surface, indices=surface["indices"] * 3)]
        for budget, expected in ((4, 1), (5, 3)):
            actor = dict(path="player", surfaces=[surface])
            grid.regions(cells, [actor], budget, {0: fine})
            self.assertEqual(len(actor["surfaces"][0]["indices"]), expected * 3)

    def test_grid_culls_only_matching_faces(self):
        def cube(x):
            points = [[i & 1, (i >> 1) & 1, i >> 2] for i in range(8)]
            faces = [
                (0, 1, 3, 2),
                (4, 6, 7, 5),
                (0, 4, 5, 1),
                (2, 3, 7, 6),
                (0, 2, 6, 4),
                (1, 5, 7, 3),
            ]
            ids = [i for a, b, c, d in faces for i in (a, b, c, a, c, d)]
            return dict(at=[x, 0, 0], surfaces=[dict(points=points, indices=ids)])

        cells = [cube(0), cube(1), cube(2.01), cube(3.01)]
        partial = cube(0)
        partial["surfaces"][0]["indices"][3:6] = [0, 1, 2]
        self.assertIsNone(grid.box_faces(partial))
        cells[-1]["surfaces"][0]["points"][0][0] = 0.2
        grid.simplify(cells)
        self.assertEqual(
            [len(c["surfaces"][0]["indices"]) for c in cells], [30, 30, 36, 36]
        )

    def test_empty_transform_constructor(self):
        self.assertTrue(aot.needs_basis_snapshot(
            "L2 construct target=temp[1]:Transform3D type=Transform3D args=[]"
        ))

    def test_basis_storage(self):
        read = "get_named target=temp[1]:Basis name=basis source=local[0]:Transform3D\n"
        axis = "get_named target=temp[2]:Vector3 name=x source=temp[1]:Basis"
        self.assertFalse(aot.needs_basis_snapshot(read + axis))
        self.assertTrue(
            aot.needs_basis_snapshot(
                read + "assign target=local[2]:Basis source=temp[1]:Basis"
            )
        )
        self.assertTrue(
            aot.needs_basis_snapshot(
                "get_named target=temp[1]:Transform3D name=global_transform"
            )
        )

    def test_touch_chords(self):
        data = {"actions": ["jump", "move_forward"]}
        spec = "move_forward:jump,move_forward+jump"
        self.assertEqual(
            build2d.touch_controls(data, spec, chords=True)[2][-1], "FORW+JUMP"
        )
        with self.assertRaises(ValueError):
            build2d.touch_controls(data, spec)
        for bad in (":jump+jump", ":jump+unknown", "jump:jump"):
            with self.assertRaises(ValueError):
                build2d.touch_controls(data, bad, chords=True)

    def test_touch_shortcuts_leave_room_for_scene_buttons(self):
        actions = {"actions": ["move_forward", "jump", "reset_position"]}
        spec = ":move_forward+jump,reset_position"
        controls = build2d.touch_controls(actions, spec, chords=True)
        buttons = list(touch_art.layout(controls))
        self.assertEqual([(x, y) for _, x, y, *_ in buttons], [(952, 504), (960, 64)])
        for _, x, y, w, h, _ in buttons:
            self.assertTrue(y + h < 235 or y - h > 365)
        # Keep the usual two-column layout on a 2D canvas.
        self.assertEqual([p[1:3] for p in touch_art.layout(controls, False)], [(968, 222), (968, 378)])

    def test_touch_pad_coverage(self):
        rows, weights = ui.pad_profile()
        self.assertEqual(len(rows), 42)
        self.assertLessEqual(len(weights), 512)
        quadrant = []
        for start, end, offset in rows:
            self.assertTrue(0 <= start < end <= 42)
            row = [64] * start + weights[offset:offset + end - start] + [0] * (42 - end)
            self.assertEqual(len(row), 42)
            self.assertEqual(row, sorted(row, reverse=True))
            quadrant.append(row)
        self.assertEqual(quadrant, [list(col) for col in zip(*quadrant)])
        self.assertTrue(any(0 < x < 32 for x in weights))
        self.assertTrue(any(32 < x < 64 for x in weights))

    def test_touch_pad_bounds(self):
        actions = [
            "move_left",
            "move_right",
            "move_forward",
            "move_back",
            "jump",
            "reset_position",
        ]
        spec = "move_left,move_right,move_forward:move_back,jump,move_forward+jump,reset_position"
        controls = build2d.touch_controls({"actions": actions}, spec, chords=True)
        buttons = list(touch_art.layout(controls))
        self.assertEqual(len(buttons), 7)
        for i, (_, x, y, w, h, _) in enumerate(buttons):
            self.assertTrue(w <= x <= 1024 - w and h <= y <= 600 - h)
            for _, bx, by, bw, bh, _ in buttons[:i]:
                self.assertTrue(abs(bx - x) >= w + bw or abs(by - y) >= h + bh)

    def test_linear_damping(self):
        for ticks in (60, 90, 120):
            for value in (0, 0.1, 0.5, 2, ticks, ticks * 2):
                damping = spatial.bullet_damping(value, ticks)
                self.assertAlmostEqual(
                    max(0, 1 - damping / ticks), max(0, 1 - value / ticks)
                )

    def test_palette_requires_single_texel_per_face(self):
        image = Image.new("RGB", (2, 1))
        image.putdata([(255, 0, 0), (0, 255, 0)])
        png = io.BytesIO()
        image.save(png, "PNG")
        flat = dict(
            texture=0,
            color=0xFFFFFF,
            indices=list(range(6)),
            repeat=True,
            uv=[[0.2, 0]] * 3 + [[-0.15, 0.8]] * 3,
        )
        seam = dict(flat, uv=[[0.2, 0], [0.9, 0], [0.2, 0]] * 2)
        tinted = dict(flat, color=0x7F7F7F)
        masked = dict(flat, alpha=1, cutoff=.5)
        scene = dict(
            textures=[base64.b64encode(png.getvalue())],
            objects=[dict(surfaces=[flat, seam, tinted, masked])],
        )
        lod.bake_palettes(scene)
        self.assertEqual(flat["face_colors"], [0xFF0000, 0x00FF00])
        self.assertNotIn("texture", flat)
        for s in (seam, tinted, masked):
            self.assertIn("texture", s)
            self.assertNotIn("face_colors", s)

    def test_model_delta_wrap_and_seams(self):
        # Two vertices, optional UVs, and triangles sharing indices. The
        # payload beyond xyz and the face metadata must remain bit exact.
        pack = struct.pack
        for uv in (False, True):
            start = 52
            faces = start + 24 + (8 if uv else 0)
            header = pack("<4sI7I16x", b"C3M2" if uv else b"C3M1", 1,
                          0, 2, 2, 0, 0, start, faces)
            prefix = header + pack("<3H6s", 65535, 10, 3, b"opaque")
            actual = prefix + pack("<3H6s", 1, 7, 3, b"second")
            expected = prefix + pack("<3H6s", 2, 65533, 0, b"second")
            if uv:
                actual += pack("<4H", 1, 65535, 0, 1)
                expected += pack("<4H", 1, 65535, 65535, 2)
            actual += pack("<3H4s3H4s", 1, 0, 1, b"info", 0, 1, 1, b"mask")
            expected += pack("<3H4s3H4s", 1, 65535, 0, b"info", 65535, 1, 1, b"mask")
            self.assertEqual(spatial.delta_model(actual), expected)
            for invalid in (b"", header, actual[:-1], actual[:28]+bytes(4)+actual[32:]):
                with self.assertRaises(ValueError):
                    spatial.delta_model(invalid)

    def test_optional_model_compressor(self):
        raw = bytes(range(256)) * 400
        fallback = spatial.deflate(raw)
        with patch("ctypes.util.find_library", return_value=None):
            self.assertEqual(spatial.dense_model(raw, fallback), fallback)
        result = spatial.dense_model(raw, fallback)
        self.assertLessEqual(len(result), len(fallback))
        self.assertEqual(zlib.decompress(result, -15), raw)

    def test_lod_keeps_joint_seams(self):
        surface = dict(points=[[0, 0, 0], [0, 0, 0], [1, 0, 0], [0, 1, 0]],
                       joints=[7, 2, 3, 4], indices=[0, 2, 3, 1, 2, 3])

        def keep_second(out, indices, *_):
            out[:3] = indices[3:]
            return 3

        lod.simplify(surface, 1, keep_second)
        self.assertEqual(surface["joints"], [2, 3, 4])
        self.assertEqual(surface["indices"], [0, 1, 2])

    def test_bad_mesh_never_reaches_native_simplifier(self):
        for indices in ([0, 1], [0, 0, 2], [[0, 0, 0]]):
            with self.assertRaises(ValueError):
                lod.simplify(dict(points=[[0, 0, 0]], indices=indices), 5, None)

    def test_indexed_concave_preserves_winding_q16_and_padding(self):
        pts = [[-1.25, 1, 3], [3, -4, 0], [1, 2, 3]]
        shapes = [dict(kind=kind, vertices=pts[:]) for kind in (6, 5, 6)]
        node = dict(path="road", body3=dict(shapes=shapes), children=[])
        streams = lod.pack_shapes({"scene": node}, min_points=1, separate_meshes=True)
        self.assertEqual([s["stream"] for s in shapes], [0, 1, 0])
        self.assertEqual(streams[0], streams[1])
        raw = spatial.indexed_mesh(streams[0])
        self.assertEqual(struct.unpack("<II9i4H", raw), (3, 1, *streams[0], 0, 1, 2, 0))
        self.assertEqual(struct.unpack_from("<6H", spatial.indexed_mesh(streams[0]*2), 44),
                         (0, 1, 2, 0, 1, 2))
        with self.assertRaises(ValueError):
            spatial.indexed_mesh(streams[0][:-1])

    def test_sectors_keep_positions_and_material_boundaries(self):
        from platforms.godot.aot import terrain
        pts = [[-100, 1, 0], [-80, 0, 0], [0, 0, 0], [100, 0, 0], [70, 2, 0]]
        s = dict(points=pts, indices=[0, 1, 2, 2, 3, 4], face_colors=[8, 42])
        parts = list(terrain.partition(dict(path="world", at=[7, 3, 0], surfaces=[s]), 16))
        self.assertEqual(len(parts), 2)
        for part, color, ids in zip(parts, (8, 42), ([0, 1, 2], [2, 3, 4])):
            self.assertEqual(part["bit"], 16)
            surface, = part["surfaces"]
            self.assertEqual(surface["face_colors"], [color])
            for i, j in zip(surface["indices"], ids):
                vertex = surface["points"][i]
                self.assertLess(max(map(abs, vertex)), 16)
                world = [x*part["scale"] + y for x, y in zip(vertex, part["at"])]
                self.assertEqual(world, [pts[j][0]+7, pts[j][1]+3, 0])

    def test_composed_camera_lenses(self):
        cam = dict(script=True, current=False, valid=True, path="eyes",
                   eye=[0, 0, 0], forward=[1, 0, 0], vertical=True, fov=74)
        scene = dict(objects=[dict(at=[1, 0, 0])], cameras=[cam, dict(cam)])
        data = dict(composition=True, scenes={"car":dict(live_camera=True),
                                             "truck":dict(live_camera=True)})
        self.assertEqual(spatial.initial_view(data, scene)["cameras"], [cam])
        self.assertEqual(len(scene["cameras"]), 2)
        scene["cameras"][1]["fov"] = 58
        self.assertEqual(spatial.initial_view(data, scene)["cameras"], [cam])
        self.assertEqual(scene["cameras"][1]["fov"], 58)
        data["scenes"]["car"]["children"] = [data["scenes"].pop("truck")]
        with self.assertRaisesRegex(ValueError, "por cena"):
            spatial.initial_view(data, scene)
        data["composition"] = False
        self.assertIs(spatial.initial_view(data, scene), scene)

    def test_terrain_batches_keep_face_colors_and_locality(self):
        from platforms.godot.aot import terrain
        # Source order interleaves two hills 100 m apart. Cutting by row
        # number would give both sectors a radius over 50 m.
        points = [[x + dx, y, 0] for x in (0, 100)
                  for dx, y in ((0, 0), (1, 0), (0, 1))]
        surface = dict(points=points, indices=list(range(6)) * 500,
                       face_colors=list(range(1000)))
        obj = dict(path="hills", at=[0, 0, 0], surfaces=[surface])
        regions = list(terrain.partition(obj, 1, 0))
        self.assertEqual(len(regions), 2)
        for side, region in enumerate(regions):
            self.assertLess(region["radius"], 1)
            part = region["surfaces"][0]
            self.assertEqual(part["face_colors"], list(range(side, 1000, 2)))
            self.assertEqual(len(part["indices"]), 1500)

    def test_terrain_visibility_above_slot_63(self):
        from platforms.godot.aot import terrain
        surface = dict(points=[[20, 0, 0], [21, 0, 0], [20, 1, 0]], indices=[0, 1, 2])
        objects = [dict(path=f"tree{i}", at=[i*80, 0, 0], surfaces=[surface]) for i in range(70)]
        children = [dict(type="MeshInstance3D", mesh_slot=i) for i in range(70)]
        data = dict(renderer=dict(objects=objects), scenes={"root":dict(children=children)})
        regions = terrain.prepare(data, 12000)
        self.assertEqual(children[69]["terrain_high"], 1 << 37)
        self.assertEqual(regions[-1]["bit"], 1 << 69)
        code = terrain.defines(regions)
        self.assertIn("C3D_TERRAIN_WORDS 3", code)
        self.assertIn(",63,64,65,66,67,68,69};", code)

    def test_terrain_visibility_above_slot_31(self):
        from platforms.godot.aot import terrain
        surface = dict(points=[[20, 0, 0], [21, 0, 0], [20, 1, 0]], indices=[0, 1, 2],
                       alpha=.8, texture=0, uv=[[0,0],[1,0],[0,1]])
        objects = [dict(path=f"tree{i}", at=[0, 0, 0], surfaces=[surface], layers=2)
                   for i in range(34)]
        children = [dict(type="MeshInstance3D", mesh_slot=i) for i in range(34)]
        data = dict(renderer=dict(objects=objects), scenes={"root":dict(children=children)})
        regions = terrain.prepare(data, 12000)
        self.assertEqual(children[31]["grid_mask"], 1 << 31)
        self.assertEqual(children[32]["terrain_high"], 1)
        self.assertEqual(children[33]["terrain_high"], 2)
        self.assertEqual(regions[-1]["bit"], 1 << 33)
        self.assertEqual(regions[-1]["layers"], 2)
        self.assertEqual(regions[-1]["surfaces"][0]["alpha"], .8)
        self.assertIn("C3D_WIDE_TERRAIN", terrain.defines(regions))

    def test_terrain_retries_smaller_cells_and_counts_only_valid_faces(self):
        from platforms.godot.aot import terrain
        points = [[x + dx, y, 0] for x in (-100, 100)
                  for dx, y in ((0, 0), (1, 0), (0, 1))]
        # Every coarse chunk spans both islands. Finer cells keep only the
        # nearer island active. The last face has no area.
        surface = dict(points=points, indices=list(range(6)) * 2600 + [0, 0, 0])
        obj = dict(path="town", at=[0, 0, 0], surfaces=[surface])
        node = dict(type="MeshInstance3D", mesh_slot=0)
        data = dict(renderer=dict(objects=[obj]), scenes={"root": node})
        regions = terrain.prepare(data, 5002)
        self.assertEqual(1, node["grid_mask"])
        self.assertNotIn("mesh_slot", node)
        self.assertEqual(5200, sum(len(r["surfaces"][0]["indices"]) // 3 for r in regions))
        self.assertTrue(all(98 <= r["end"] - r["radius"] <= 100 for r in regions))

    def test_large_uv_triangles_keep_area_and_wrapping(self):
        from platforms.godot.aot import terrain
        uv = [[-127, 0], [128, 0], [-127, 45]]
        s = dict(points=[p+[1] for p in uv], uv=uv, indices=[0, 1, 2], repeat=True,
                 colors=[[1, 1, 1]]*3, face_colors=[12])
        out = terrain.repeat_uv(s)
        for p, tex in zip(out["points"], out["uv"]):
            self.assertTrue(all(-16 <= t < 16 and float(x-t).is_integer() for x, t in zip(p, tex)))
        area = 0
        for i, j, k in zip(*[iter(out["indices"])]*3):
            a, b, c = (out["points"][v] for v in (i, j, k))
            cross = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
            self.assertGreater(cross, 0)
            area += cross
        self.assertEqual(area, 255*45)
        self.assertEqual(out["face_colors"], [12]*(len(out["indices"])//3))

    def test_remap_moves_pool_grid_and_wheels_together(self):
        mapping = {0: 4, 1: 0, 2: 5, 3: 1, 4: 2, 5: 3}
        nodes = [dict(body3=dict(meshes=[1]), shifts=[0, 3, 4]),
                 dict(grid_mask=1<<3), dict(mesh_slot=2, wheel_meshes=[2])]
        spatial.remap_slots(nodes, mapping)
        self.assertEqual(nodes, [dict(body3=dict(meshes=[0]), shifts=[0, 2, 3]),
                                 dict(grid_mask=2), dict(mesh_slot=5, wheel_meshes=[5])])

    def test_static_mesh_batches_preserve_faces_and_owner(self):
        points = [[i, 1, 2] for i in range(38292)]
        mesh = dict(kind=6, child=4, index=2, vertices=points, disabled=True)
        body = dict(type="StaticBody3D", path="track", body3=dict(shapes=[mesh]), children=[])
        spatial.split_static_meshes({"scene": body})
        parts = body["body3"]["shapes"]
        self.assertEqual(len(parts), 10)
        self.assertEqual([p["first_face"] for p in parts], [i * 1365 for i in range(10)])
        self.assertTrue(all(len(p["vertices"]) <= 4096 and len(p["vertices"]) % 3 == 0 for p in parts))
        self.assertTrue(all(p["child"] == 4 and p["index"] == 2 and p["disabled"] for p in parts))
        self.assertEqual([v for p in parts for v in p["vertices"]], points)
        body["body3"]["shapes"] = [dict(mesh, child=i, index=i) for i in range(4)]
        spatial.split_static_meshes({"scene": body})
        parts = body["body3"]["shapes"]
        self.assertEqual(len(parts), 40)
        self.assertEqual([p["child"] for p in parts], [i // 10 for i in range(40)])
        self.assertTrue(all(p["disabled"] for p in parts))
        body["body3"]["shapes"] = [dict(kind=1)] * 16385
        with self.assertRaisesRegex(ValueError, "16384 formas"):
            spatial.split_static_meshes({"scene": body})

    def test_shared_shape_coordinates_and_rounding(self):
        half = 0.5 / 65536
        shapes = [dict(vertices=[[half, -half, 1]] * 16) for _ in range(2)]
        node = dict(path="mesh", body3=dict(shapes=shapes), children=[])
        self.assertEqual(lod.pack_shapes({"scene": node}), [(1, 0, 65536) * 16])
        self.assertEqual(shapes, [{"stream": 0}, {"stream": 0}])
        shapes.append(dict(vertices=[[0, 0, 32768]] * 16))
        with self.assertRaises(ValueError):
            lod.pack_shapes({"scene": node})

    def test_small_convex_buffer(self):
        shape = dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
        node = dict(path="tetrahedron", body3=dict(shapes=[shape]), children=[])
        self.assertFalse(lod.pack_shapes({"scene": node}))
        streams = lod.pack_shapes({"scene": node}, min_points=1)
        self.assertEqual(streams, [(0, 0, 0, 65536, 0, 0, 0, 65536, 0, 0, 0, 65536)])
        self.assertEqual(shape, {"stream": 0})

    def test_inline_query_requires_a_single_use_and_release(self):
        query = "temp[1]:PhysicsRayQueryParameters3D"
        hit = "temp[2]:Dictionary"
        script = Script("camera.gd", f"""func probe() -> void
  L1 call_native_static_validated target={query} method=PhysicsRayQueryParameters3D.create args=[local[1]:Vector3, local[2]:Vector3]
  L1 call_method_bind_validated target={hit} base=local[3]:PhysicsDirectSpaceState3D method=PhysicsDirectSpaceState3D.intersect_ray args=[{query}]
  L1 assign target=local[4]:Dictionary source={hit}
  L1 clear_temporaries addresses=[{query}, {hit}]""")
        create, cast, store, release = script.functions[0].lines
        fused = list(immediate_rays([create, cast, store, release]))
        self.assertEqual([line[1] for line in fused], ["direct_ray", "assign", "clear_temporaries"])
        self.assertEqual(fused[0][2]["target"], hit)
        self.assertEqual(fused[0][2]["base"], cast[2]["base"])
        other = ("L1", "clear_temporaries", dict(addresses=f"[{hit}]"))
        for lines in ([create, cast], [create, cast, other], [create, cast, store, other],
                      [create, cast, cast, release], [create, store, cast, release]):
            self.assertEqual(list(immediate_rays(lines)), lines)

    def test_query_schedule(self):
        for callback in ("_process", "_physics_process", "probe"):
            data = dict(
                physics2d={},
                globals={},
                main="main",
                scenes={"main": dict(type="Node", children=[])},
                bullet=True,
                scripts={
                    "res://test.gd": f"extends Node\nfunc {callback}(delta):\n    return $Ray.is_colliding()\n"
                },
            )
            ir = f"func {callback}() -> void\n  L1 call target=temp[1]:Variant base=member[6]:Node function=is_colliding args=[]"
            project = aot.Project(data, {"res://test.gd": ir})
            self.assertEqual(project.frame_rays(), callback == "_process")
            typed = ir.replace(
                "function=is_colliding", "method=ShapeCast3D.is_colliding"
            )
            self.assertEqual(
                aot.Project(data, {"res://test.gd": typed}).frame_rays(),
                callback == "_process",
            )
            script2d.compile_all(data)
            self.assertEqual(bool(data.get("process_rays")), callback == "_process")


if __name__ == "__main__":
    unittest.main()
