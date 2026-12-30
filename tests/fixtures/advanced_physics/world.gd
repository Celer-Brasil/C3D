extends Node

var tick := 0

func _ready() -> void:
	$Rig2/Bone2.freeze = true
	$Rig/Simulation.physical_bones_start_simulation()

func _physics_process(_delta: float) -> void:
	tick += 1
	if tick == 4:
		$Rig2/Bone2.simulate_physics = true
		$Rig2/Bone2.freeze = false
	$Feet2.move_and_slide()
	$Feet3.move_and_slide()
	if tick == 80:
		$Car.engine_force = 60.0
	if tick == 140:
		$Car.engine_force = 0.0
		$Car.brake = 12.0
	if tick == 150:
		$Arm.add_excluded_object($Wall.get_rid())

func verify_cloth() -> bool:
	var rid = $Cloth.get_physics_rid()
	var pinned = PhysicsServer3D.soft_body_is_point_pinned(rid,0)
	var pos = PhysicsServer3D.soft_body_get_point_global_position(rid,0)
	var mass = PhysicsServer3D.soft_body_get_total_mass(rid)
	var area = PhysicsServer3D.soft_body_get_bounds(rid)
	return pinned and pos.y == 2.0 and mass == $Cloth.total_mass and area.size.x > 0.5

func move_pin() -> void:
	var rid = $Cloth.get_physics_rid()
	PhysicsServer3D.soft_body_pin_point(rid,8,true)
	PhysicsServer3D.soft_body_move_point(rid,8,Vector3(0,1.5,0))
	PhysicsServer3D.soft_body_set_total_mass(rid,3.0)

func server3():
	return PhysicsServer3D

func duplicate_cloth() -> RID:
	var copy = PhysicsServer3D.soft_body_create()
	PhysicsServer3D.soft_body_set_space(copy, $Road.get_world_3d().space)
	PhysicsServer3D.soft_body_set_mesh(copy, $Cloth.mesh.get_rid())
	return copy
