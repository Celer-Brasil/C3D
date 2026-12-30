"""Differential integration test with both physics spaces running in one export."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native  # noqa: E402


def project(folder, ticks, iterations):
    (folder / "project.godot").write_text(f"""config_version=5
[application]
config/name="Integration"
run/main_scene="res://world.tscn"
[display]
window/size/viewport_width=640
window/size/viewport_height=360
[physics]
common/physics_ticks_per_second={ticks}
2d/solver/solver_iterations={iterations}
3d/solver/solver_iterations={iterations}
[rendering]
renderer/rendering_method="gl_compatibility"
""")
    (folder / "world.gd").write_text("""extends Node
var tick := 0

func _physics_process(_dt: float) -> void:
    tick += 1
""")
    resources = [
        "[gd_scene format=3]",
        '[ext_resource type="Script" path="res://world.gd" id="1"]',
    ]
    nodes = [
        '[node name="Integration" type="Node"]',
        'script = ExtResource("1")',
        '[node name="Anchor" type="StaticBody2D" parent="."]',
    ]
    resources.append('[sub_resource type="BoxMesh" id="mesh"]')
    nodes.append(
        '[node name="Visual" type="MeshInstance3D" parent="."]\nmesh = SubResource("mesh")'
    )
    nodes.append(
        '[node name="Camera" type="Camera3D" parent="."]\nposition = Vector3(0,0,10)\ncurrent = true'
    )
    for dim, shape in [(2, "Circle"), (3, "Sphere")]:
        (folder / f"custom{dim}.gd").write_text(f"""extends RigidBody{dim}D
var calls := 0

func _integrate_forces(state: PhysicsDirectBodyState{dim}D) -> void:
    calls += 1
    state.integrate_forces()
""")
        resources.insert(
            2,
            f'[ext_resource type="Script" path="res://custom{dim}.gd" id="custom{dim}"]',
        )
        radius = 8 if dim == 2 else 0.2
        resources.append(
            f'[sub_resource type="{shape}Shape{dim}D" id="free{dim}"]\nradius = {radius}'
        )
        for index, damp in enumerate((0, 0.1, 3, 72, 3)):
            script = (
                f'custom_integrator = true\nscript = ExtResource("custom{dim}")'
                if index == 4
                else ""
            )
            name = f"Free{dim}_{index}"
            velocity = "Vector2(60,0)" if dim == 2 else "Vector3(60,0,0)"
            spin = "1.0" if dim == 2 else "Vector3(0,0,1)"
            nodes.append(f"""[node name="{name}" type="RigidBody{dim}D" parent="."]
collision_layer = 0
collision_mask = 0
can_sleep = false
linear_damp_mode = 1
angular_damp_mode = 1
linear_damp = {damp}
angular_damp = {damp}
linear_velocity = {velocity}
angular_velocity = {spin}
{script}
[node name="Shape" type="CollisionShape{dim}D" parent="{name}"]
shape = SubResource("free{dim}")""")
    nodes.append('[node name="Anchor3" type="StaticBody3D" parent="."]')
    for i, damp in enumerate((0.25, 0.5, 0.8, 1)):
        nodes.append(f"""[node name="Load{i}" type="RigidBody3D" parent="."]
collision_layer = 0
collision_mask = 0
can_sleep = false
[node name="Shape" type="CollisionShape3D" parent="Load{i}"]
shape = SubResource("free3")
[node name="Hold{i}" type="PinJoint3D" parent="."]
node_a = NodePath("../Anchor3")
node_b = NodePath("../Load{i}")
params/damping = {damp}""")
    for radius in (2, 4, 8, 12, 16, 24):
        resources.append(
            f'[sub_resource type="CircleShape2D" id="r{radius}"]\nradius = {radius}'
        )
        for mass in (1, 2):
            name = f"Rotor{radius}_{mass}"
            nodes.append(f"""[node name="{name}" type="RigidBody2D" parent="."]
gravity_scale = 0.0
collision_layer = 0
collision_mask = 0
mass = {mass}.0
can_sleep = false
[node name="Shape" type="CollisionShape2D" parent="{name}"]
shape = SubResource("r{radius}")
[node name="Pin{name}" type="PinJoint2D" parent="."]
node_a = NodePath("../Anchor")
node_b = NodePath("../{name}")
motor_enabled = true
motor_target_velocity = 1.0""")
    (folder / "world.tscn").write_text("\n".join(resources + nodes) + "\n")


def run(folder, addon, ticks, iterations):
    project(folder, ticks, iterations)
    result = subprocess.run(
        [
            os.getenv("GODOT", "godot"),
            "--headless",
            "--fixed-fps",
            str(ticks),
            "--path",
            folder,
            "-s",
            ROOT / "tests/integration_reference.gd",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    if "ERROR:" in result.stderr:
        raise ValueError(result.stderr)
    samples = [
        json.loads(s[4:]) for s in result.stdout.splitlines() if s.startswith("REF ")
    ]
    assert len(samples) == ticks
    archive = folder.parent / "test.zip"
    subprocess.run(
        [sys.executable, ROOT / "platforms/godot/export.py", folder, "--zip", archive],
        timeout=240,
        check=True,
    )
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder.parent)
    oracle = folder.parent / "reference.json"
    oracle.write_text(json.dumps(samples))
    for fps in sorted({ticks, 30}):
        subprocess.run(
            [
                "node",
                ROOT / "tests/godot_integration.js",
                folder.parent / "GIntegration",
                addon,
                oracle,
                str(iterations),
                str(fps),
            ],
            timeout=30,
            check=True,
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as path:
        addon = Path(path) / "world.node"
        build_native.build(["box2d", "bullet"], addon, host=True)
        for ticks, iterations in [(30, 8), (60, 16), (90, 24)]:
            folder = Path(path) / str(ticks) / "project"
            folder.mkdir(parents=True)
            run(folder, addon, ticks, iterations)
