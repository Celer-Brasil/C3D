"""Replay all 73 Platformer 3D pickups, preserving the original player and enemy spawns."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_patrol import ACTOR, checked_blob, build_replay, save_frame, prepare as patrol

FIXTURE = ROOT / "tests/fixtures/platformer_archipel"


def original_project(work, local):
    """Keep all authored scenes, scripts, meshes, physics and project settings."""
    from tests.godot_cubio import copy_project

    project = work / "platformer"
    copy_project(local, project, FIXTURE.parent / "platformer_full")
    options = dict(version=1, runtime="app1", touch=":move_forward+jump,reset_position",
                   android_renderer="mobile", instances=3, recycle=True,
                   scale=4, triangle_budget=12000, raster_triangles=12000, fast_paint=True,
                   bullet_kib=1360, compact_runtime=True, sd_assets=True)
    (project / "c3d.export.json").write_text(json.dumps(options, indent=2) + "\n")
    return project


def prepare(work, local, checkpoint=False, touch_ui=False, *, original_shots=False):
    project = patrol(work, local, True, original_shots=original_shots)
    # Keep all five authored text layers and the original coin script. Face
    # the camera even while the character is running towards the viewer.
    player = project / "player/player.tscn"
    text = player.read_text()
    # Use offsets in glyph pixels for the extrusion. World-space separation
    # would spread the digits apart when the camera approaches from the side.
    layers = text.split('type="Label3D"')
    assert len(layers) == 6
    for i, layer in enumerate(layers[1:]):
        if i:
            transform = next(line for line in layer.splitlines() if line.startswith("transform ="))
            layer = layer.replace(transform + "\n", "", 1)
        layers[i + 1] = layer.replace(
            "no_depth_test = true",
            "no_depth_test = true\nbillboard = 1\nfixed_size = true\npixel_size = 0.00185"
            f"\noffset = Vector2(0, {32 - i * 1.25})\noutline_size = 3",
            1,
        )
    player.write_text('type="Label3D"'.join(layers))
    lock = json.loads((ACTOR / "files.json").read_text())
    path = lock["prefix"] + "game.tscn"
    original = checked_blob(local, lock["revision"], path, lock["files"][path]).decode()
    scene = project / "game.tscn"
    pilot = scene.read_text()

    def section(name):
        return pilot[pilot.index(f'[node name="{name}"'):].split("\n[node ", 1)[0]

    # Keep the exact authored hierarchy, transforms and PhysicsMaterials.
    # Use the supported grid and sun in place of the stage reflection probes.
    level = original[:original.index('[node name="TouchScreenUI"')]
    level = (level[:level.index('[node name="Stage"')] + section("GridMap") + "\n"
             + level[level.index('[node name="Coins"'):])
    level = level.replace(
        'uid="uid://bf8hajxlmh3lw" path="res://stage/stage.tscn" id="1_ybvw5"',
        'path="res://stage/grid_map.scn" id="1_t0f53"',
    )
    if checkpoint:
        level = level.replace("-9.49833, -3.84189, 3.9334", "2.531099, -3.64925, -6.75325")
    level = "\n".join(s for s in level.splitlines() if "touch_screen_ui" not in s)
    scene.write_text(level + "\n" + section("Sun"))
    name = "Lookout" if checkpoint else "Archipel"
    g = project / "project.godot"
    g.write_text(g.read_text().replace('config/name="Sentinel"', f'config/name="{name}"'))
    options = project / "c3d.export.json"
    options.write_text(json.dumps(dict(json.loads(options.read_text()), nodes=544, bullet_kib=1432), indent=2) + "\n")
    if touch_ui:
        from tests.godot_platformer import add_touch_ui
        add_touch_ui(project, local)
        config = json.loads(options.read_text())
        # Leave room for the HUD in a fragmented S31 heap. In particular the
        # entire CLRN image and its BSS must fit in one contiguous allocation.
        config.update(nodes=564 if original_shots else 556, compact_runtime=True, bullet_kib=1360)
        options.write_text(json.dumps(config, indent=2) + "\n")
    return project.rename(work / name.lower())


def compare(reference, actual):
    def poses(text):
        return [json.loads(line[5:]) for line in text.splitlines() if line.startswith("POSE ")]
    expected, observed = poses(reference), poses(actual)
    assert len(expected) == len(observed) == 10
    for a, b in zip(expected, observed):
        assert len(a) == len(b) == 14 and a[:2] == b[:2]
        assert math.dist(a[2:5], b[2:5]) < 0.0001, (a, b)
        # C3D uses 16-bit turns and a polynomial approximation to sine.
        assert math.dist(a[5:], b[5:]) < 0.004, (a, b)
    assert math.dist(observed[0][5:], observed[2][5:]) > 1
    assert observed[0][2:] == observed[8][2:] and observed[1][2:] == observed[9][2:]

    def emissions(text):
        return [line.split()[1:] for line in text.splitlines() if line.startswith("BURST ")]
    bursts = emissions(actual)
    assert len(bursts) == 73 and bursts == emissions(reference)
    assert len({target for _, target in bursts}) == 73
    assert any(coin != target for coin, target in bursts)  # Stacked coins

    def rows(text):
        return [line for line in text.splitlines() if line.startswith("COIN ")]
    expected, observed = rows(reference), rows(actual)
    assert len(expected) == len(observed) == 73
    for a, b in zip(expected, observed):
        assert a == b, (a, b)
    names = {line.split()[1] for line in expected}
    assert len(names) == 73 and set(expected[-1].split()[-1].split(",")) == names
    assert observed[-1].split()[2:4] == ["73", "73"]
    return observed


def check_asset_failures(replay, parts):
    # Exercise the same generated executable. Each failed startup gets its
    # own working directory, including its own copy of the sidecar files.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "inspect"
        path.mkdir()
        first = parts["assets.bin"]
        for name, payload in parts.items():
            if name != "assets.bin":
                (path / name).write_bytes(payload)
        for bad in (None, first[:-1], bytes([first[0] ^ 1]) + first[1:]):
            if bad is not None:
                (path / "assets.bin").write_bytes(bad)
            result = subprocess.run([replay], cwd=tmp, capture_output=True, text=True, timeout=30)
            assert result.returncode == 1 and "APP1 error" in result.stderr, result.stderr
            assert "runtime error:" not in result.stderr


def check_terrain(work):
    """Sample the native joystick route without depending on exact dithering."""
    import numpy as np

    def channels(frame):
        image = np.fromfile(work / (frame + ".raw"), dtype=">u2").reshape(600, 1024)
        return image >> 11, (image >> 5) & 63, image & 31

    r, g, b = channels("walk")
    # The platform under the coins and the metal shell of the player's head.
    assert ((r > b) & (g < r * 2))[125:255, 195:355].sum() > 3000
    assert ((r < 10) & (g < 20) & (b < 16))[267:295, 475:542].sum() > 1000
    r, g, b = channels("leap")
    assert ((r > 27) & (g > 55) & (b > 27))[:269, 160:392].sum() < 100
    r, g, b = channels("fire")
    assert ((r > 24) & (b < 6) & (g < 12))[205:312, 63:195].sum() > 200


def test(work, local, output, checkpoint=False, s31_replay=None, touch_ui=False, sd_assets=False,
         s31_capture=None, original=False):
    if original:
        touch_ui = sd_assets = True
    original_shots = touch_ui and sd_assets
    if s31_capture and not original_shots:
        raise ValueError("A captura dos disparos requer --touch-ui e --sd-assets")
    if s31_capture and s31_replay and s31_capture.resolve() == s31_replay.resolve():
        raise ValueError("Escolha arquivos diferentes para a medição e a captura")
    project = (original_project(work, local) if original else
               prepare(work, local, checkpoint, touch_ui, original_shots=original_shots))
    if original_shots:
        lock = json.loads((ACTOR / "files.json").read_text())
        path = lock["prefix"] + "player/bullet/bullet.tscn"
        assert (project / "player/bullet/bullet.tscn").read_bytes() == checked_blob(
            local, lock["revision"], path, lock["files"][path]
        )
    if sd_assets:
        options = project / "c3d.export.json"
        options.write_text(json.dumps(dict(json.loads(options.read_text()), sd_assets=True), indent=2) + "\n")
    name = project.name
    if output:
        output.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output / f"{name}-godot.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(project.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(project))
        shutil.copyfile(project / "LICENSE.md", output / "LICENSE.md")
    bundle = (output or work) / f"{name}.zip"
    options = ["--all", output] if output else ["--zip", bundle]
    subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", project, "--native-app", *options],
        check=True, timeout=480,
        env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")),
    )
    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None and not any(n.endswith(".js") for n in z.namelist())
        prefix = "NPlatformer3D/" if original else f"N{name.title()}/"
        binary = z.read(prefix + "main.clrn")
        assert binary[:4] == b"CLRN" and binary[112:116] == b"APP1"
        assert json.loads(z.read(prefix + "app.json"))["main"] == "main.clrn"
        parts = {Path(n).name: z.read(n) for n in z.namelist()
                 if n in (prefix + "assets.bin", prefix + "assets1.bin")}
    report = dict(module_bytes=len(binary), sha256=hashlib.sha256(binary).hexdigest())
    if parts:
        report["asset_bytes"] = {name: len(payload) for name, payload in parts.items()}
        for part, payload in parts.items():
            assert payload == (work / "inspect" / part).read_bytes()
    if not checkpoint:
        godot = [os.getenv("GODOT", "godot"), "--headless", "--path", project]
        subprocess.run([*godot, "--import"], check=True, timeout=100)
        ref = subprocess.run(
            [*godot, "--fixed-fps", "120", "--script", FIXTURE / "reference.gd"],
            check=True, capture_output=True, text=True, timeout=90,
        )
        assert "ERROR:" not in ref.stderr, ref.stderr
        replay = build_replay(work, FIXTURE / "replay.cpp")
        result = subprocess.run([replay], cwd=work, text=True, capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr[-4000:])
        assert "runtime error:" not in result.stderr, result.stderr
        report["trace"] = compare(ref.stdout, result.stdout)
        if original:
            _, changed, *samples = next(row.split() for row in result.stdout.splitlines()
                                         if row.startswith("PROBES "))
            # Centers read back from the original sky-only camera in Godot 4.8 GL.
            # Allow for tone mapping, downsampling and RGB565 quantization.
            reference = (0x65677a, 0x758cb0, 0x5672b2, 0x879baf, 0x758cb0, 0x6b6d7f)
            assert len(samples) == 6 and int(changed) > 0
            for color, expected in zip(samples, reference):
                c = int(color, 16)
                native = (c >> 11 << 3, (c >> 5 & 63) << 2, (c & 31) << 3)
                assert max(abs(channel - (expected >> shift & 255))
                           for channel, shift in zip(native, (16, 8, 0))) <= 22, color
            report.update(probe_pixels=int(changed), sky_rgb565=samples)
            report["glow_pixels"] = int(next(row.split()[1] for row in result.stdout.splitlines()
                                             if row.startswith("GLOW ")))
        if original_shots:
            def shot_samples(log):
                return [json.loads(line[5:]) for line in log.splitlines() if line.startswith("SHOT ")]

            expected = shot_samples(ref.stdout)
            samples = shot_samples(result.stdout)
            assert len(expected) == len(samples) == 7
            for a, b in zip(expected, samples):
                assert a[0] == b[0] and a[3] == b[3] and math.dist(a[1:3], b[1:3]) < 1e-5, (a, b)
            trail = next(row for row in result.stdout.splitlines() if row.startswith("TRAIL "))
            live, particles, illumination = map(int, trail.split()[1:])
            report["shots"] = dict(godot=expected, app1=samples, live=live,
                                   trail_pixels=particles, light_pixels=illumination)
        report["emissions"] = [line.split()[1:] for line in result.stdout.splitlines()
                               if line.startswith("BURST ")]
        report["particle_pixels"] = int(next(line.split()[1] for line in result.stdout.splitlines()
                                              if line.startswith("SPARKS ")))
        report["scene"] = next(line for line in result.stdout.splitlines() if line.startswith("ARCHIPEL "))
        if parts:
            report["reads"] = next(line for line in result.stdout.splitlines() if line.startswith("ASSETS "))
            check_asset_failures(replay, parts)
        if touch_ui:
            assert "HUD OK" in result.stdout
            check_terrain(work)
            report["touch_ui"] = True
        print("Godot == APP1", report["scene"])
        if s31_replay or s31_capture:
            from tests.godot_bowling import device_replay

            budget = json.loads((project / "c3d.export.json").read_text())["bullet_kib"]
            if s31_replay:
                device_replay(bundle, work, s31_replay, budget, driver=FIXTURE / "profile.cpp",
                              app_name="NIslandTest", steps=1024)
            if s31_capture:
                device_replay(bundle, work, s31_capture, budget, driver=FIXTURE / "capture.cpp",
                              app_name="NIslandTest", steps=290)
    print(name, "OK", len(binary), report["sha256"])
    if output:
        (output / (name+".json")).write_text(json.dumps(report, indent=2)+"\n")
        for frame in work.glob("*.raw"):
            target = output / f"{name}-{frame.name}"
            shutil.copyfile(frame, target)
            save_frame(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="Checkout godot-demo-projects")
    parser.add_argument("--all", type=Path, help="Projeto editável, Linux, Windows, Android e S31")
    parser.add_argument("--sd-assets", action="store_true", help="Carregar recursos separados do módulo APP1 pelo microSD")
    parser.add_argument("--touch-ui", action="store_true", help="Usar a cena de toque original e o perfil compacto")
    parser.add_argument("--checkpoint", action="store_true", help="Também exportar a partida junto à primeira moeda")
    parser.add_argument("--s31-replay", type=Path, help="ZIP separado para medir os mesmos 1024 passos na S31")
    parser.add_argument("--s31-capture", type=Path, help="ZIP de diagnóstico que mantém o quadro com três disparos por 25 s")
    parser.add_argument("--original", action="store_true", help="Projeto Platformer 3D original, com joystick e recursos no SD")
    args = parser.parse_args()
    if args.original and args.checkpoint:
        parser.error("--checkpoint altera a cena de partida e não pode ser usado com --original")
    if args.original:
        args.touch_ui = args.sd_assets = True
    if args.s31_capture and not (args.touch_ui and args.sd_assets):
        parser.error("--s31-capture requer --touch-ui e --sd-assets")
    for checkpoint in range(1 + args.checkpoint):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp), args.local, args.all, bool(checkpoint), args.s31_replay, args.touch_ui, args.sd_assets,
                 args.s31_capture, args.original)
