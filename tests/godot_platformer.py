"""Differential replay of Platformer 3D's Player, follow camera and shots."""

import json
import argparse
import math
import os
import shutil
import subprocess
import tempfile
import zipfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.godot_cubio import copy_project  # noqa: E402
from tests.godot_gridmap import FIXTURE as GRID, rows  # noqa: E402
from tests.godot_character import build_replay  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/platformer_actor"
TOUCH = "move_left,move_right,move_forward,move_back:jump,move_forward+jump,shoot,reset_position"


def prepare(work, local, *, original_shots=False):
    project = work / "pilot"
    copy_project(local, project, GRID)
    copy_project(local, project, FIXTURE)
    g = project / "project.godot"
    g.write_text(
        g.read_text()
        .replace('config/name="Platformer 3D"', 'config/name="Pilot"')
        .replace("[physics]", "[physics]\ncommon/max_physics_steps_per_frame=16")
    )
    (project / "c3d.export.json").write_text(
        json.dumps(
            dict(
                version=1,
                runtime="app1",
                touch=TOUCH,
                android_renderer="mobile",
                instances=3,
                recycle=True,
                nodes=56,
                scale=2,
                profile=True,
                fast_paint=True,
            ),
            indent=2,
        )
        + "\n"
    )
    level = (project / "game.tscn").read_text()
    stage = (project / "stage/stage.tscn").read_text()
    grid = stage[stage.index('[node name="GridMap"') :].split("\n[node ", 1)[0]
    player = level[level.index('[node name="Player"') :].split("\n[node ", 1)[0]
    (project / "game.tscn").write_text(f"""[gd_scene format=3]
[ext_resource type="PackedScene" path="res://stage/grid_map.scn" id="1_t0f53"]
[ext_resource type="PackedScene" path="res://player/player.tscn" id="4_ray4s"]

[ext_resource type="PackedScene" path="res://coin/coin.tscn" id="3_coin"]

[node name="Game" type="Node3D"]

{grid}
{player}
[node name="Coin" parent="." instance=ExtResource("3_coin")]
position = Vector3(-8.0, -4.0, 3.93)
rotation = Vector3(0,1.57,0)

[node name="HighCoin" parent="." instance=ExtResource("3_coin")]
position = Vector3(-5.0, -0.5, 3.93)
rotation = Vector3(0,1.57,0)

[node name="Sun" type="DirectionalLight3D" parent="."]
rotation = Vector3(-0.9, 0.5, 0)
""")
    # Keep the five label paths referenced by the unmodified player.gd.
    path = project / "player/player.tscn"
    text = path.read_text()
    text = text.replace(
        '[node name="Player" type="CharacterBody3D"',
        '''[sub_resource type="FontVariation" id="Tracked"]
spacing_glyph = 2

[sub_resource type="StyleBoxFlat" id="Shell"]
bg_color = Color(0.035, 0.078, 0.12, 0.91)
border_color = Color(0.64, 0.88, 0.94, 0.54)
border_width_left = 2
border_width_top = 2
border_width_bottom = 2
border_width_right = 2
corner_radius_top_left = 34
corner_radius_top_right = 34
corner_radius_bottom_left = 34
corner_radius_bottom_right = 34

[sub_resource type="StyleBoxFlat" id="Coin"]
bg_color = Color(1,0.7,0.1,1)
border_color = Color(1,0.91,0.49,1)
border_width_left = 4
border_width_top = 4
border_width_bottom = 4
border_width_right = 4
corner_radius_top_left = 18
corner_radius_top_right = 18
corner_radius_bottom_left = 18
corner_radius_bottom_right = 18

[node name="Player" type="CharacterBody3D"''',
    )
    labels = """[node name="Wallet" type="Panel" parent="."]
offset_left = 26.0
offset_top = 26.0
offset_right = 245.0
offset_bottom = 94.0
theme_override_styles/panel = SubResource("Shell")

[node name="Token" type="Panel" parent="Wallet"]
offset_left = 16.0
offset_top = 16.0
offset_right = 52.0
offset_bottom = 52.0
theme_override_styles/panel = SubResource("Coin")

[node name="Inset" type="ColorRect" parent="Wallet/Token"]
offset_left = 15.0
offset_top = 10.0
offset_right = 21.0
offset_bottom = 26.0
color = Color(0.82,0.38,0.03,1)

[node name="Caption" type="Label" parent="Wallet"]
offset_left = 66.0
offset_right = 154.0
offset_bottom = 68.0
text = "MOEDAS"
theme_override_fonts/font = SubResource("Tracked")
vertical_alignment = 1
theme_override_font_sizes/font_size = 16
theme_override_colors/font_color = Color(0.78,0.91,1,1)

[node name="CoinCount" type="Label" parent="."]
unique_name_in_owner = true
offset_left = 184.0
offset_top = 26.0
offset_right = 230.0
offset_bottom = 94.0
text = "0"
horizontal_alignment = 1
vertical_alignment = 1
theme_override_font_sizes/font_size = 28
theme_override_colors/font_color = Color(1,0.84,0.4,1)
"""
    for name in ("Parallax", "Parallax2", "Parallax3", "Parallax4"):
        labels += (
            f'\n[node name="{name}" type="Label" parent="CoinCount"]\nvisible = false\ntheme_override_font_sizes/font_size = 28\n'
        )
    text = (
        text[: text.index('[node name="CoinCount"')]
        + labels
        + "\n"
        + text[text.index('[node name="AnimationTree"') :]
    )
    path.write_text(
        text[: text.index('[node name="BlobShadow"')] + '\n[editable path="Player"]\n'
    )
    if not original_shots:
        path = project / "player/bullet/bullet.tscn"
        text = path.read_text()
        text = (
            text[: text.index('[node name="CPUParticles3D"')]
            + text[
                text.index('[node name="CollisionShape3D"') : text.index(
                    '[node name="OmniLight3D"'
                )
            ]
        )
        text = (
            text[: text.index("tracks/1/type")]
            + text[text.index('[sub_resource type="Animation" id="Animation_i372c"') :]
        )
        text = (
            text[: text.index("tracks/1/type")]
            + text[text.index("tracks/2/type") : text.index("tracks/3/type")].replace(
                "tracks/2/", "tracks/1/"
            )
            + text[text.index('[sub_resource type="AnimationLibrary"') :]
        )
        path.write_text(
            text.replace("radial_segments = 16", "radial_segments = 8").replace(
                "rings = 8", "rings = 3"
            )
        )
    # A bare directional light leaves the original metallic coin almost
    # black without the reflection probes from the full scene.
    material = project / "coin/coin_material.tres"
    material.write_text(material.read_text().replace("metallic = 1.0", "shading_mode = 0"))
    path = project / "coin/coin.tscn"
    lines = path.read_text().splitlines(keepends=True)

    def section(a, b):
        return "".join(lines[a - 1 : b])

    coin = (
        section(1, 14)
        + section(89, 117)
        + section(118, 155)
        + section(181, 182)
        + section(184, 219)
        + section(220, 229)
        + section(238, len(lines))
    )
    path.write_text(
        coin.replace("radial_segments = 16", "radial_segments = 10")
    )
    return project


def add_touch_ui(project, local):
    """Keep the upstream CanvasLayer, availability check and action buttons."""
    from platforms.godot.touch_art import stick_textures, texture

    copy_project(local, project, FIXTURE / "touch")
    hud = project / "touch_screen_ui/touch_screen_ui.tscn"
    textures = hud.parent / "virtual_joystick/textures"
    base, cap = stick_textures()
    base.save(textures / "joystick_base_outline.png")
    cap.save(textures / "joystick_tip_arrows.png")
    text = hud.read_text()
    text = text.replace('[sub_resource type="CanvasTexture" id="CanvasTexture_7o5bd"]\n\n', '')
    resources = []
    for action, label in (("jump", "PULAR"), ("shoot", "ATIRAR")):
        for down in (0, 1):
            key = f"{action}_{down}"
            texture(action, label, down).save(hud.parent / f"{key}.png")
            resources.append(f'[ext_resource type="Texture2D" path="res://touch_screen_ui/{key}.png" id="{key}"]')
        text = text.replace(f'text = "{action.upper()}"',
                            f'offset_top = 98.0\ntheme_override_font_sizes/font_size = 18\n'
                            f'theme_override_constants/outline_size = 4\ntext = "{label}"')
        text = text.replace('self_modulate = Color(0, 0, 0, 1)\nscale = Vector2(124, 124)\n'
                            'texture_normal = SubResource("CanvasTexture_7o5bd")',
                            f'position = Vector2(15, 2)\ntexture_normal = ExtResource("{action}_0")\n'
                            f'texture_pressed = ExtResource("{action}_1")', 1)
    hud.write_text(text.replace('[node name="TouchScreenUI"', "\n".join(resources) + '\n\n[node name="TouchScreenUI"'))
    scene = project / "game.tscn"
    text = scene.read_text()
    marker = "[sub_resource " if "[sub_resource " in text else "[node "
    text = text.replace(marker,
        '[ext_resource type="PackedScene" path="res://touch_screen_ui/touch_screen_ui.tscn" id="hud"]\n\n' + marker, 1)
    scene.write_text(text + '\n[node name="TouchScreenUI" parent="." instance=ExtResource("hud")]\n')
    options = project / "c3d.export.json"
    config = json.loads(options.read_text())
    config.update(nodes=max(68, config["nodes"]), touch=":move_forward+jump,reset_position")
    options.write_text(json.dumps(config, indent=2) + "\n")


def test(work, local, output):
    project = prepare(work, local)
    add_touch_ui(project, local)
    if output:
        output.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(
            output / "pilot-godot.zip", "w", zipfile.ZIP_DEFLATED
        ) as z:
            for path in sorted(project.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(project))
        shutil.copyfile(project / "LICENSE.md", output / "LICENSE.md")
    godot = [os.getenv("GODOT", "godot"), "--headless", "--path", project]
    subprocess.run([*godot, "--import"], check=True, timeout=90)
    reference = subprocess.run(
        [*godot, "--fixed-fps", "120", "--script", FIXTURE / "reference.gd"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        timeout=90,
    ).stdout
    ref = rows(reference, "TRACE")
    assert len(ref) == 61
    bundle = (output or work) / "pilot.zip"
    options = ["--all", output] if output else ["--zip", bundle]
    subprocess.run(
        [
            sys.executable,
            ROOT / "platforms/godot/export.py",
            project,
            "--native-app",
            *options,
        ],
        check=True,
        timeout=420,
        env=dict(os.environ, C3D_AOT_INSPECT=str(work / "inspect")),
    )
    with zipfile.ZipFile(bundle) as z:
        assert z.testzip() is None and not any(n.endswith(".js") for n in z.namelist())
        assert json.loads(z.read("NPilot/app.json"))["main"] == "main.clrn"
        binary = z.read("NPilot/main.clrn")
        assert binary[:4] == b"CLRN" and binary[112:116] == b"APP1"
    replay = build_replay(work, FIXTURE / "replay.cpp")
    native = subprocess.run(
        [replay], check=True, cwd=work, text=True, capture_output=True, timeout=90
    )
    assert "runtime error:" not in native.stderr, native.stderr
    actual = rows(native.stdout, "TRACE")
    analog, expected = rows(native.stdout, "STICK"), rows(reference, "STICK")
    assert len(expected) == 8
    for a, b in zip(analog, expected, strict=True):
        assert math.dist(a, b) < 0.0001, (a, b)
    errors = [[], [], [], [], [], []]
    for r, v in zip(ref, actual, strict=True):
        assert len(r) == len(v) == 22
        for i in (0, 4, 8, 21):
            assert r[i] == v[i], (i, r, v)
        for i, values in zip((1, 5, 9, 12, 15, 18), errors, strict=True):
            if i != 9 or v[8]:
                values.append(math.dist(r[i : i + 3], v[i : i + 3]))
    assert actual[12][-1] == 0 and actual[18][-1] == 1 and actual[-1][-1] == 2
    assert actual[24][2] > -1 and actual[31][8] and not actual[-1][8]
    assert max(errors[0]) < 0.004 and max(errors[1]) < 0.004
    assert max(errors[2][:3]) < 0.004
    assert all(max(e) < 0.03 for e in errors[3:])
    report = dict(
        module_bytes=len(binary),
        player_m=max(errors[0]),
        camera_m=max(errors[1]),
        launch_m=max(errors[2][:3]),
        shot_including_bounces_m=max(errors[2]),
        joints_m=[max(e) for e in errors[3:]],
    )
    print("Platformer OK", report)
    if output:
        (output / "reference.json").write_text(
            json.dumps(dict(**report, godot=ref, app1=actual, stick_godot=expected, stick_app1=analog), indent=2) + "\n"
        )
        for path in work.glob("*.raw"):
            shutil.copyfile(path, output / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Raiz do checkout godot-demo-projects"
    )
    parser.add_argument(
        "--all",
        type=Path,
        help="Gerar também o projeto Godot, Linux, Windows e APK de teste",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.local, args.all)
