"""Verify Atol on APP1 with real Bullet 3D physics, 15,000 triangles and CELER_APP_VIDEO_V1."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GDNC = os.environ.get("GDNC") or shutil.which("gdnc")
GODOT = os.environ.get("GODOT") or shutil.which("godot")

HARNESS_CPP = r"""
#include "app.cpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static int64_t microsFn() {
    using namespace std::chrono;
    return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
static void logLine(const char *s) { fprintf(stderr, "%s\n", s); }
#include "host_asset.h"

static uint16_t fb[2][600 * 1024];
static uint8_t workSram[32768] __attribute__((aligned(16)));
static int curFb = 0;
static int workHits = 0;

static uint16_t *acquireFb(void *, int32_t *stride, uint32_t *flags) {
    if (stride) *stride = 1024;
    if (flags) *flags = CELER_APP_VIDEO_DIRECT | CELER_APP_VIDEO_RETAINED;
    return fb[curFb];
}
static void *videoWork(void *, uint32_t bytes) {
    if (bytes > sizeof(workSram)) return nullptr;
    ++workHits;
    return workSram;
}

int main(int argc, char **argv) {
    modulePath = argv[1];
    bool rigidTest = argc > 2 && strcmp(argv[2], "rigid") == 0;
    CelerAppFrameVideo vf{};
    auto &assets = vf.audio.touch.assets;
    auto &frame = assets.jobs.base;
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(vf);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = fb[0];
    frame.log = logLine;
    frame.micros = microsFn;
    assets.assetAbi = CELER_APP_ASSETS_V1;
    assets.loadAsset = readAsset;
    vf.videoAbi = CELER_APP_VIDEO_V1;
    vf.acquireFb = acquireFb;
    vf.videoWork = videoWork;

    auto step = [&](int ms, int tx = -1, int ty = -1) {
        frame.nowMs += ms;
        frame.deltaMs = ms;
        frame.touchX = tx;
        frame.touchY = ty;
        vf.videoFlags = 0;
        int rc = app::core_app(&frame);
        std::vector<uint8_t>().swap(assetBlock);
        if (rc > 1) {
            fprintf(stderr, "APP1_FAIL rc=%d at %u ms\n", rc, frame.nowMs);
            exit(1);
        }
        if (vf.videoFlags & CELER_APP_VIDEO_SWAP)
            curFb ^= 1;
    };

    step(0);
    if (rigidTest) {
        // Sail north into the floating RigidBody3D barrel placed ahead of Barco.
        int barrel = app::find(app::root, "Barril1");
        if (!barrel) { fprintf(stderr, "NO_BARREL\n"); return 2; }
        auto p0 = app::nodes[barrel].v[app::P_position];
        for (int i = 0; i < 15; ++i) step(22);
        // Drag upward (north) for ~2s to ram Barril1 at (0, 0.25, -1.2).
        for (int i = 0; i < 90; ++i) step(22, 500, 300 - (i < 10 ? i * 8 : 80));
        step(22, -1, -1);
        for (int i = 0; i < 40; ++i) step(22);
        auto p1 = app::nodes[barrel].v[app::P_position];
        float dx = p1.x - p0.x, dy = p1.y - p0.y, dz = p1.z - p0.z;
        fprintf(stderr, "RIGID_BARREL p0=%.3f,%.3f,%.3f p1=%.3f,%.3f,%.3f disp=%.3f workHits=%d\n",
                p0.x, p0.y, p0.z, p1.x, p1.y, p1.z, dx*dx + dy*dy + dz*dz, workHits);
        return 0;
    }

    // 1. Sea (atol.tscn): 140 frames (~3s)
    for (int i = 0; i < 140; ++i) step(22);
    // 2. Quick tap at harbor -> disembark to praia.tscn
    step(22, 500, 300);
    step(22, 500, 300);
    step(22, -1, -1);
    // 3. Walk Marujo on beach (praia.tscn)
    for (int i = 0; i < 20; ++i) step(22);
    for (int i = 0; i < 35; ++i) step(22, 500 - (i < 10 ? i * 8 : 80), 300);
    step(22, -1, -1);
    for (int i = 0; i < 45; ++i) step(22);
    // 4. Walk back to pier and re-embark to atol.tscn
    for (int i = 0; i < 40; ++i) step(22, 500 + (i < 10 ? i * 8 : 80), 300);
    step(22, -1, -1);
    step(22, 500, 300);
    step(22, 500, 300);
    step(22, -1, -1);
    for (int i = 0; i < 20; ++i) step(22);
    fprintf(stderr, "ATOL_APP1_OK workHits=%d\n", workHits);
    return 0;
}
"""

BARREL_GD = """extends RigidBody3D

func _physics_process(delta: float) -> void:
\tvar onda: float = Expedicao.onda(position)
\tvar submersao: float = onda + 0.18 - position.y
\tif submersao > 0.0:
\t\tvar empuxo: float = minf(submersao * 26.0, 22.0)
\t\tapply_central_impulse(Vector3(0.0, empuxo * mass * delta, 0.0))
\tvar corrente: Vector3 = Expedicao.deriva(position)
\tapply_central_impulse(Vector3(corrente.x, 0.0, corrente.z) * (0.45 * mass * delta))
"""


def compile_and_run_harness(inspect_dir: Path, mode: str) -> str:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from platforms.godot.aot import spatial

    objs = [str(o) for o in spatial.host_objects()]
    src = inspect_dir / "harness_verify.cpp"
    exe = inspect_dir / "harness_verify"
    src.write_text(HARNESS_CPP)
    sdk = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")).resolve()
    subprocess.run(
        [
            "g++", "-std=c++17", "-fwrapv", "-O2",
            "-I", str(inspect_dir),
            "-I", str(ROOT / "platforms/godot/aot"),
            "-I", str(sdk / "tools/native/common"),
            str(src),
            str(ROOT / "platforms/godot/aot/raster.cpp"),
            *objs,
            "-o", str(exe),
        ],
        check=True,
        timeout=90,
    )
    proc = subprocess.run(
        [str(exe), str(inspect_dir / "main.clrn"), mode],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=45,
    )
    return proc.stdout


@unittest.skipUnless(GODOT and GDNC, "Godot e GDNC necessarios")
class AtolApp1Test(unittest.TestCase):
    def export_app1(self, project: Path, inspect_dir: Path, zip_path: Path) -> str:
        env = dict(
            os.environ,
            GDNC=GDNC,
            C3D_APP_TRIANGLES="15000",
            C3D_APP_FAST_PAINT="1",
            C3D_PROFILE="1",
            C3D_APP_NODES="320",
            C3D_APP_SD_ASSETS="1",
            C3D_AOT_INSPECT=str(inspect_dir),
        )
        proc = subprocess.run(
            [sys.executable, str(ROOT / "platforms/godot/export.py"), str(project), "--native-app", "--zip", str(zip_path)],
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=240,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)
        return proc.stdout

    def test_atol_15k_sea_and_beach_direct_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            inspect_dir = Path(tmp) / "inspect"
            zip_path = Path(tmp) / "NAtol.zip"
            out = self.export_app1(ROOT / "examples/atol", inspect_dir, zip_path)
            self.assertIn("C3D S31 OK", out)
            log = compile_and_run_harness(inspect_dir, "tour")
            self.assertIn("ATOL_APP1_OK", log)
            self.assertIn("peak_visible=15000 dropped=0", log)
            m = re.search(r"workHits=(\d+)", log)
            self.assertIsNotNone(m)
            self.assertGreater(int(m.group(1)), 200)

    def test_atol_with_buoyant_rigidbody3d_props(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "atol_rigid"
            shutil.copytree(ROOT / "examples/atol", project, ignore=shutil.ignore_patterns(".godot"))
            (project / "barril.gd").write_text(BARREL_GD)
            tscn = (project / "atol.tscn").read_text()
            tscn = tscn.replace(
                '[ext_resource type="Script" path="res://atol.gd" id="1"]',
                '[ext_resource type="Script" path="res://atol.gd" id="1"]\n'
                '[ext_resource type="Script" path="res://barril.gd" id="barril_gd"]',
                1,
            )
            tscn = tscn.replace(
                '[sub_resource type="SphereShape3D" id="Casco"]',
                '[sub_resource type="BoxShape3D" id="CaixaBarril"]\nsize = Vector3(0.75, 0.75, 0.75)\n\n'
                '[sub_resource type="StandardMaterial3D" id="MadeiraBarril"]\n'
                'shading_mode = 0\nalbedo_color = Color(0.68, 0.41, 0.19, 1)\n\n'
                '[sub_resource type="BoxMesh" id="MalhaBarril"]\n'
                'material = SubResource("MadeiraBarril")\nsize = Vector3(0.75, 0.75, 0.75)\n\n'
                '[sub_resource type="SphereShape3D" id="Casco"]',
                1,
            )
            barrels = ""
            for idx, (bx, bz) in enumerate(((0.0, -1.3), (2.4, -1.8), (-2.3, -2.1), (1.8, 0.6)), 1):
                barrels += (
                    f'\n[node name="Barril{idx}" type="RigidBody3D" parent="."]\n'
                    f'position = Vector3({bx}, 0.25, {bz})\n'
                    f'mass = 1.2\nlinear_damp = 2.2\nangular_damp = 2.8\n'
                    f'script = ExtResource("barril_gd")\n\n'
                    f'[node name="Forma" type="CollisionShape3D" parent="Barril{idx}"]\n'
                    f'shape = SubResource("CaixaBarril")\n\n'
                    f'[node name="Malha" type="MeshInstance3D" parent="Barril{idx}"]\n'
                    f'mesh = SubResource("MalhaBarril")\n'
                )
            (project / "atol.tscn").write_text(tscn + barrels)
            # Confirm pure Godot 4.8 loads the modified scene without errors.
            check = subprocess.run(
                [GODOT, "--headless", "--path", str(project), "--quit-after", "5"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
            )
            self.assertEqual(check.returncode, 0, check.stdout)
            self.assertNotIn("ERROR:", check.stdout)
            inspect_dir = Path(tmp) / "inspect"
            zip_path = Path(tmp) / "NAtolRigid.zip"
            out = self.export_app1(project, inspect_dir, zip_path)
            self.assertIn("C3D S31 OK", out)
            log = compile_and_run_harness(inspect_dir, "rigid")
            self.assertIn("peak_visible=15000 dropped=0", log)
            m = re.search(r"RIGID_BARREL .* disp=([0-9.]+)", log)
            self.assertIsNotNone(m, log)
            self.assertGreater(float(m.group(1)), 0.25, log)


if __name__ == "__main__":
    unittest.main()
