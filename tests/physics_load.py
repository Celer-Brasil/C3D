"""Generate a mixed Godot stress scene with N active bodies per dimension."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("count", type=int, choices=range(1, 61))
parser.add_argument("--active", action="store_true", help="Impulse every extra body once per second")
parser.add_argument("--legacy", action="store_true")
parser.add_argument("--stock-contacts", action="store_true", help="Use Bullet's default iteration loop")
parser.add_argument("--serial", action="store_true")
parser.add_argument("--detail", action="store_true")
parser.add_argument("--seconds", type=int, default=60)
args = parser.parse_args()
base = ROOT / "build/dynamics" / f"load{args.count}"
base.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / "project"
    shutil.copytree(ROOT / "tests/fixtures/mixed_physics", project, ignore=shutil.ignore_patterns(".godot"))
    scene = project / "world.tscn"
    source = scene.read_text()
    source = source.replace(
        '[node name="DualLab"',
        '''[sub_resource type="BoxShape3D" id="small"]
size = Vector3(0.28, 0.28, 0.28)
[sub_resource type="BoxMesh" id="cube"]
size = Vector3(0.28, 0.28, 0.28)
material = SubResource("copper")
[sub_resource type="BoxShape3D" id="groundShape"]
size = Vector3(14, 0.4, 12)
[sub_resource type="RectangleShape2D" id="lower"]
size = Vector2(440, 12)
[node name="DualLab"''',
    )
    source, connection = source.split("[connection ", 1)
    source += """[node name="Ground" type="StaticBody3D" parent="."]
position = Vector3(0, -0.2, 0)
[node name="Shape" type="CollisionShape3D" parent="Ground"]
shape = SubResource("groundShape")
[node name="Lower" type="StaticBody2D" parent="."]
position = Vector2(405, 300)
[node name="Shape" type="CollisionShape2D" parent="Lower"]
shape = SubResource("lower")
"""
    for i in range(args.count - 1):
        source += f"""[node name="Drop{i}" type="RigidBody2D" parent="."]
position = Vector2({210 + 36 * (i % 12)}, {160 - 36 * (i // 12)})
can_sleep = false
[node name="Marker" type="ColorRect" parent="Drop{i}"]
offset_left = -12.0
offset_top = -12.0
offset_right = 12.0
offset_bottom = 12.0
color = Color(0.2,0.9,0.73,1)
[node name="Collider" type="CollisionShape2D" parent="Drop{i}"]
shape = SubResource("ball")
[node name="Block{i}" type="RigidBody3D" parent="."]
position = Vector3({-2.2 + (i % 10) * 0.5}, {1 + 0.4 * (i // 10)}, {1 + 0.45 * (i // 10)})
can_sleep = false
[node name="Shape" type="CollisionShape3D" parent="Block{i}"]
shape = SubResource("small")
[node name="Visual" type="MeshInstance3D" parent="Block{i}"]
mesh = SubResource("cube")
"""
    scene.write_text(source + "[connection " + connection)
    archive = base / "app.zip"
    subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", project, "--zip", archive], check=True
    )
    with zipfile.ZipFile(archive) as package:
        package.extractall(base)
    subprocess.run(
        [
            sys.executable,
            ROOT / "tests/profile_dynamics.py",
            base / "GDualLab",
            "--moving",
            *(["--active"] if args.active else []),
            *(["--detail"] if args.detail else []),
            *(["--legacy"] if args.legacy else []),
            *(["--stock-contacts"] if args.stock_contacts else []),
            *(["--serial"] if args.serial else []),
            "--seconds",
            str(args.seconds),
        ],
        check=True,
    )
    print(base / "GDualMeter")
