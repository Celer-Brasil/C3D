"""Exercise native queries, shape signals and custom body integration in an exported Godot scene."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.dynamics import build_native  # noqa: E402


def prepare(p):
    shutil.copytree(
        ROOT / "tests/fixtures/mixed_physics",
        p,
        ignore=shutil.ignore_patterns(".godot"),
    )
    s = (p / "world.tscn").read_text()
    s = s.replace(
        '[sub_resource type="CircleShape2D"',
        '[ext_resource type="Script" path="res://custom.gd" id="custom"]\n[sub_resource type="CircleShape2D"',
        1,
    )
    s = s.replace(
        '[node name="DualLab"',
        '''[sub_resource type="SphereShape3D" id="sphere"]
radius = 0.15
[node name="DualLab"''',
    ).replace(
        '[connection signal="body_entered"',
        '''[node name="Custom" type="RigidBody2D" parent="."]
position = Vector2(300,100)
collision_layer = 0
collision_mask = 0
center_of_mass_mode = 1
center_of_mass = Vector2(3,0)
inertia = 2500.0
custom_integrator = true
can_sleep = false
script = ExtResource("custom")
[node name="Collider" type="CollisionShape2D" parent="Custom"]
shape = SubResource("ball")
[node name="Mass3" type="RigidBody3D" parent="."]
position = Vector3(2,2,2)
collision_layer = 0
collision_mask = 1
center_of_mass_mode = 1
center_of_mass = Vector3(0.1,0,0)
inertia = Vector3(2,3,4)
axis_lock_linear_y = true
can_sleep = false
[node name="Collider" type="CollisionShape3D" parent="Mass3"]
shape = SubResource("sphere")
[node name="Belt2" type="StaticBody2D" parent="."]
position = Vector2(500,100)
constant_linear_velocity = Vector2(4,5)
constant_angular_velocity = 2.0
collision_layer = 16
collision_mask = 0
[node name="Shape" type="CollisionShape2D" parent="Belt2"]
shape = SubResource("ball")
[node name="Belt3" type="StaticBody3D" parent="."]
position = Vector3(12,2,2)
constant_linear_velocity = Vector3(4,5,6)
constant_angular_velocity = Vector3(0,0,2)
collision_layer = 16
collision_mask = 0
[node name="Shape" type="CollisionShape3D" parent="Belt3"]
shape = SubResource("sphere")
[node name="Scan2" type="ShapeCast2D" parent="."]
position = Vector2(130,230)
shape = SubResource("ball")
target_position = Vector2(0,120)
[node name="Scan3" type="ShapeCast3D" parent="."]
position = Vector3(-1,2,3)
shape = SubResource("sphere")
target_position = Vector3(0,0,-6)
[node name="RayInside" type="RayCast2D" parent="."]
position = Vector2(90,300)
target_position = Vector2(0,50)
hit_from_inside = true
[connection signal="body_shape_entered" from="Gate" to="." method="_shape_in"]
[connection signal="body_shape_exited" from="Gate" to="." method="_shape_out"]
[connection signal="body_entered"''',
    )
    (p / "world.tscn").write_text(s)
    with (p / "world.gd").open("a") as f:
        f.write(
            """
var entered := 0
var exited := 0
func _shape_in(_rid: RID, _other: Node2D, shape_id: int, local: int) -> void:
    entered += 1 + shape_id + local
func _shape_out(_rid: RID, _other: Node2D, shape_id: int, local: int) -> void:
    exited += 1 + shape_id + local
func query() -> bool:
    var q = PhysicsRayQueryParameters2D.create(Vector2(130,230),Vector2(130,350))
    var hit = $Ball.get_world_2d().direct_space_state.intersect_ray(q)
    return hit.collider == $Floor
var integration_count := 0
var sync_count := 0
var monitor_count := 0
func _integrate_server(state: PhysicsDirectBodyState2D, tag: int) -> void:
    if tag == 42 and state.get_step() > 0:
        integration_count += 1
    state.set_linear_velocity(Vector2(0,120))
func _sync_server(state: PhysicsDirectBodyState3D) -> void:
    if state.get_linear_velocity().y < 0:
        sync_count += 1
func _watch_server(status: int, _rid: RID, _instance: int, _remote: int, _local: int) -> void:
    if status == PhysicsServer2D.AREA_BODY_ADDED:
        monitor_count += 1
func spawn_pair() -> Array:
    var circle = PhysicsServer2D.circle_shape_create()
    PhysicsServer2D.shape_set_data(circle, 6.0)
    var ball = PhysicsServer2D.body_create()
    PhysicsServer2D.body_set_mode(ball,PhysicsServer2D.BODY_MODE_RIGID)
    PhysicsServer2D.body_add_shape(ball,circle)
    PhysicsServer2D.body_set_space(ball,$Ball.get_world_2d().space)
    PhysicsServer2D.body_set_state(ball,PhysicsServer2D.BODY_STATE_TRANSFORM,Transform2D(0.0,Vector2(440,60)))
    var sphere = PhysicsServer3D.sphere_shape_create()
    PhysicsServer3D.shape_set_data(sphere,0.2)
    var orb = PhysicsServer3D.body_create()
    PhysicsServer3D.body_set_mode(orb,PhysicsServer3D.BODY_MODE_RIGID)
    PhysicsServer3D.body_add_shape(orb,sphere)
    PhysicsServer3D.body_set_space(orb,$Door.get_world_3d().space)
    PhysicsServer3D.body_set_state(orb,PhysicsServer3D.BODY_STATE_TRANSFORM,Transform3D(Basis.IDENTITY,Vector3(10,6,10)))
    PhysicsServer2D.body_set_force_integration_callback(ball,_integrate_server,42)
    PhysicsServer3D.body_set_state_sync_callback(orb,_sync_server)
    var sensor = PhysicsServer2D.area_create()
    PhysicsServer2D.area_add_shape(sensor,circle)
    PhysicsServer2D.area_set_transform(sensor,Transform2D(0.0,Vector2(440,65)))
    PhysicsServer2D.area_set_space(sensor,$Ball.get_world_2d().space)
    PhysicsServer2D.area_set_monitor_callback(sensor,_watch_server)
    return [ball,circle,orb,sphere,sensor]
func check_pair(ids: Array) -> bool:
    var a = PhysicsRayQueryParameters2D.create(Vector2(440,0),Vector2(440,200))
    var b = PhysicsRayQueryParameters3D.create(Vector3(10,8,10),Vector3(10,1,10))
    var hit2 = $Ball.get_world_2d().direct_space_state.intersect_ray(a)
    var hit3 = $Door.get_world_3d().direct_space_state.intersect_ray(b)
    var t2 = PhysicsServer2D.body_get_state(ids[0],PhysicsServer2D.BODY_STATE_TRANSFORM)
    var t3 = PhysicsServer3D.body_get_state(ids[2],PhysicsServer3D.BODY_STATE_TRANSFORM)
    var moving = t2.origin.y > 65.0 and t3.origin.y < 5.95
    var state = PhysicsServer3D.body_get_direct_state(ids[2])
    var observed = integration_count > 0 and sync_count > 0 and monitor_count == 1 and state.get_linear_velocity().y < 0.0
    var rigid = PhysicsServer3D.body_get_direct_state($Mass3.get_rid())
    var inverse = rigid.get_inverse_inertia_tensor()
    var principal = rigid.get_principal_inertia_axes()
    var tensor_ok = inverse[0][0] > 0.49 and inverse[0][0] < 0.51 and principal[1][1] == 1.0
    state.set_linear_velocity(Vector3(2,0,0))
    var updated = PhysicsServer3D.body_get_state(ids[2],PhysicsServer3D.BODY_STATE_LINEAR_VELOCITY)
    PhysicsServer2D.area_set_monitor_callback(ids[4],Callable())
    PhysicsServer2D.free_rid(ids[4])
    PhysicsServer2D.free_rid(ids[1])
    PhysicsServer3D.free_rid(ids[3])
    var cleared = PhysicsServer2D.body_get_shape_count(ids[0]) == 0 and PhysicsServer3D.body_get_shape_count(ids[2]) == 0
    PhysicsServer2D.free_rid(ids[0])
    PhysicsServer3D.free_rid(ids[2])
    return tensor_ok and updated.x == 2 and observed and moving and cleared and hit2.rid == ids[0] and hit3.rid == ids[2] and hit2.collider == null and hit3.collider == null
func test_resources() -> bool:
    var circle = PhysicsServer2D.circle_shape_create()
    PhysicsServer2D.shape_set_data(circle, 8.0)
    var body = PhysicsServer2D.body_create()
    PhysicsServer2D.body_set_mode(body,PhysicsServer2D.BODY_MODE_RIGID)
    PhysicsServer2D.body_add_shape(body,circle)
    PhysicsServer2D.body_set_space(body,$Ball.get_world_2d().space)
    PhysicsServer2D.body_set_state(body,PhysicsServer2D.BODY_STATE_TRANSFORM,Transform2D(0.0,Vector2(400,80)))
    var a = PhysicsServer2D.body_get_shape_count(body) == 1 and PhysicsServer2D.body_get_mode(body) == PhysicsServer2D.BODY_MODE_RIGID
    PhysicsServer2D.body_set_shape_disabled(body,0,true)
    PhysicsServer2D.body_remove_shape(body,0)
    PhysicsServer2D.free_rid(body)
    PhysicsServer2D.free_rid(circle)
    var box = PhysicsServer3D.box_shape_create()
    PhysicsServer3D.shape_set_data(box,Vector3(1,1,1))
    var area = PhysicsServer3D.area_create()
    PhysicsServer3D.area_add_shape(area,box)
    PhysicsServer3D.area_set_space(area,$Door.get_world_3d().space)
    PhysicsServer3D.area_set_transform(area,Transform3D(Basis.IDENTITY,Vector3(8,2,8)))
    var b = PhysicsServer3D.area_get_shape(area,0) == box and PhysicsServer3D.shape_get_type(box) == PhysicsServer3D.SHAPE_BOX
    PhysicsServer3D.area_clear_shapes(area)
    PhysicsServer3D.free_rid(area)
    PhysicsServer3D.free_rid(box)
    var owner_id = $Floor.shape_find_owner(0)
    var collider = $Floor.shape_owner_get_owner(owner_id)
    var mat = PhysicsMaterial.new()
    mat.set_friction(0.75)
    mat.set_rough(true)
    $Floor.physics_material_override = mat
    var shared = PhysicsServer2D.body_get_shape($Floor.get_rid(),0) == $Floor/Shape.shape.get_rid()
    var original = $Gate.get_gravity()
    $Gate.set_gravity(123.0)
    var gravity_ok = $Gate.get_gravity() == 123.0 and $Gate.get_gravity_space_override_mode() == 0
    $Gate.set_gravity(original)
    return gravity_ok and a and b and shared and collider == $Floor/Shape and mat.is_rough() and $Floor.physics_material_override.get_friction() == 0.75
func test_motion() -> bool:
    var pose = Transform2D(0.0,Vector2(130,230))
    var result = KinematicCollision2D.new()
    var floor_hit = $Ball.test_move(pose,Vector2(0,120),result) and result.get_collider() == $Floor
    var params = PhysicsTestMotionParameters3D.new()
    params.from = Transform3D(Basis.IDENTITY,Vector3(-1,2,3))
    params.set_motion(Vector3(0,0,-6))
    params.set_exclude_bodies([])
    params.set_recovery_as_collision_enabled(false)
    var hit = PhysicsTestMotionResult3D.new()
    var id = $Mass3.get_rid()
    var post_hit = PhysicsServer3D.body_test_motion(id,params,hit)
    return floor_hit and post_hit and hit.get_collider() == $Post and params.get_motion().z == -6.0
func test_reuse() -> bool:
    var space = $Ball.get_world_2d().direct_space_state
    var result = PhysicsIntersectRayResult2D.new()
    var q = PhysicsRayQueryParameters2D.create(Vector2(130,230),Vector2(130,350))
    var found = space.intersect_ray_into(q,result) and result.collider == $Floor
    q.exclude = [$Floor.get_rid()]
    var missed = not space.intersect_ray_into(q,result)
    var qp = PhysicsPointQueryParameters3D.new()
    qp.position = Vector3(-1,2,0)
    var hits = PhysicsIntersectPointResult3D.new()
    var direct = $Mass3.get_world_3d().direct_space_state
    var inside = direct.intersect_point_into(qp,hits) and hits.get_intersection_count() > 0
    qp.position = Vector3(20,30,40)
    return found and missed and inside and not direct.intersect_point_into(qp,hits) and hits.get_intersection_count() == 0
func test_pairs() -> bool:
    var space = $Ball.get_world_2d().direct_space_state
    var q = PhysicsShapeQueryParameters2D.new()
    q.shape = CircleShape2D.new()
    q.transform = Transform2D(0.0, Vector2(130,287))
    var result = PhysicsCollideShapeResult2D.new()
    var found = space.collide_shape_into(q,result) and result.get_collision_count() == 1
    var normal_ok = result.get_point_on_queried_shape(0).y > result.get_point_on_colliding_shape(0).y
    q.transform = Transform2D(0.0, Vector2(130,240))
    q.motion = Vector2(0,100)
    var cast = PhysicsCastMotionResult2D.new()
    return found and normal_ok and space.cast_motion_into(q,cast) and cast.safe_fraction > 0.4 and cast.unsafe_fraction < 0.5
func rest2():
    var q = PhysicsShapeQueryParameters2D.new()
    q.collision_mask = 16
    q.shape = $Belt2/Shape.shape
    q.transform = Transform2D(0.0, Vector2(520,100))
    return $Belt2.get_world_2d().direct_space_state.get_rest_info(q)
func rest3():
    var q = PhysicsShapeQueryParameters3D.new()
    q.collision_mask = 16
    q.shape = $Belt3/Shape.shape
    q.transform = Transform3D(Basis.IDENTITY,Vector3(12.25,2,2))
    return $Belt3.get_world_3d().direct_space_state.get_rest_info(q)
func test_shape() -> bool:
    var shape = CircleShape2D.new()
    shape.radius = 8.0
    var q = PhysicsShapeQueryParameters2D.new()
    q.shape = shape
    q.transform = Transform2D(0.0, Vector2(130,300))
    var space = $Ball.get_world_2d().space
    var direct = $Ball.get_world_2d().get_direct_space_state()
    var matches = direct == PhysicsServer2D.space_get_direct_state(space)
    var hits = direct.intersect_shape(q)
    var id = q.get_shape_rid()
    var capsule = CapsuleShape2D.new()
    capsule.set_radius(30.0)
    var expanded = capsule.get_height() == 60.0 and capsule.get_mid_height() == 0.0
    capsule.set_mid_height(8.0)
    q.set_shape_rid(id)
    q.set_exclude([$Ball.get_rid()])
    q.set_collide_with_areas(false)
    var same = direct.intersect_shape(q)
    return matches and hits.size() == 1 and hits[0].collider == $Floor and same.size() == 1 and same[0].collider == $Floor and expanded and capsule.height == 68.0
func test_rid() -> bool:
    var id = $Mass3.get_rid()
    PhysicsServer3D.body_set_collision_mask(id, 4)
    var mass = PhysicsServer3D.body_get_param(id, PhysicsServer3D.BODY_PARAM_MASS)
    var locked = PhysicsServer3D.body_is_axis_locked(id, PhysicsServer3D.BODY_AXIS_LINEAR_Y)
    return mass == 1.0 and locked and PhysicsServer3D.body_get_collision_mask(id) == 4
func test_direct3() -> bool:
    var q = PhysicsShapeQueryParameters3D.new()
    q.set_shape($Mass3/Collider.get_shape())
    if q.get_shape_rid() != $Mass3/Collider.shape.get_rid():
        return false
    q.transform = Transform3D(Basis.IDENTITY,Vector3(-1,2,0))
    var space = $Mass3.get_world_3d().direct_space_state
    return not space.intersect_shape(q).is_empty()
""".replace("    ", "\t")
        )
    (p / "custom.gd").write_text(
        """extends RigidBody2D
var calls := 0
func _integrate_forces(state: PhysicsDirectBodyState2D) -> void:
    calls += 1
    state.linear_velocity = Vector2(60,0)
""".replace("    ", "\t")
    )


def device_app(source, output):
    target = output / "GDualMeter"
    shutil.copytree(source, target, dirs_exist_ok=True)
    manifest = target / "app.json"
    info = json.loads(manifest.read_text())
    info.update(name=target.name, packageName="local.c3d.gdualmeter")
    manifest.write_text(json.dumps(info, indent=2))
    main = target / "main.js"
    loop = main.read_text()
    marker = "            last=now;\n"
    if loop.count(marker) != 1:
        raise ValueError("Não encontrei o fim do quadro em main.js")
    test = (ROOT / "tests/godot_queries_s31.js").read_text()
    main.write_text(loop.replace(marker, marker + test))
    print(target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--s31",
        type=Path,
        help="Gerar também o app de diagnóstico no diretório indicado",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        dest = Path(folder)
        project = dest / "project"
        prepare(project)
        run = subprocess.run(
            [
                os.getenv("GODOT", "godot"),
                "--headless",
                "--fixed-fps",
                "60",
                "--path",
                project,
                "-s",
                ROOT / "tests/queries_reference.gd",
            ],
            capture_output=True,
            text=True,
            timeout=40,
            check=True,
        )
        if "ERROR:" in run.stderr:
            raise ValueError(run.stderr)
        sample = next(
            line[6:] for line in run.stdout.splitlines() if line.startswith("PROBE ")
        )
        print(sample, flush=True)
        archive = dest / "probe.zip"
        subprocess.run(
            [
                sys.executable,
                ROOT / "platforms/godot/export.py",
                project,
                "--zip",
                archive,
            ],
            check=True,
            timeout=240,
        )
        with zipfile.ZipFile(archive) as package:
            package.extractall(dest)
        addon = dest / "probe.node"
        build_native.build(["box2d", "bullet"], addon, host=True)
        subprocess.run(
            ["node", ROOT / "tests/godot_queries.js", dest / "GDualLab", addon, sample],
            check=True,
            timeout=30,
        )
        if args.s31:
            device_app(dest / "GDualLab", args.s31)


if __name__ == "__main__":
    main()
