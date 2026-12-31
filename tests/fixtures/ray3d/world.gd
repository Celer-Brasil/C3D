extends Node3D

var tick := 0
var query := PhysicsRayQueryParameters3D.create(Vector3(8, 0, 0), Vector3(8, 0, 3))
var saved: Dictionary
var saved_direct: Dictionary
var checks := 0
var expected_face := 0
var expected_hill := -1

func _physics_process(_delta: float) -> void:
	var x := float(tick % 5) * 8.0
	$Hero/Target.position = Vector3(x, 0, 0)
	$Hero/Target/Camera.position = Vector3(x, 0, 3)
	tick += 1
	var space := get_world_3d().direct_space_state
	var probe := $Pivot/Probe as RayCast3D
	var nearest := $Nearest as RayCast3D
	if tick > 1 and (not nearest.is_colliding() or nearest.get_collider() != $Sensor):
		return
	$Pivot.position = Vector3(8, 0, 0)
	probe.force_raycast_update()
	$Pivot.position = Vector3(12, 0, 0)
	var extra := PhysicsRayQueryParameters3D.new()
	extra.from = query.from
	extra.to = query.to
	var exclusions: Array[RID] = [$Center.get_rid()]
	extra.exclude = exclusions
	var excluded := space.intersect_ray(PhysicsRayQueryParameters3D.create(
		query.from, query.to, 0x80000000, exclusions))
	if not excluded.is_empty() or exclusions.size() != 1:
		return
	exclusions.clear()
	var snapshot := extra.exclude
	snapshot.clear()
	if not space.intersect_ray(extra).is_empty():
		return
	query.collide_with_areas = false
	query.collision_mask = 0x80000000
	var wall := space.intersect_ray(query)
	var direct := space.intersect_ray(PhysicsRayQueryParameters3D.create(
		query.from, query.to, 0x80000000))
	if tick == 1:
		saved = wall
		saved_direct = direct
	if direct.is_empty() or saved_direct.is_empty() or saved_direct.collider != $Center:
		return
	if direct.position != wall.position or saved_direct.normal != wall.normal:
		return
	query.collide_with_areas = true
	query.collide_with_bodies = false
	query.collision_mask = 2
	var sensor := space.intersect_ray(query)
	query.collide_with_bodies = true
	query.collision_mask = 4
	if not space.intersect_ray(query).is_empty():
		return
	if wall.is_empty() or sensor.is_empty() or saved.is_empty():
		return
	if saved.collider != $Center or sensor.collider != $Sensor:
		return
	if wall.rid != $Center.get_rid() or wall.collider_id != $Center.get_instance_id():
		return
	if wall.shape != 0 or not wall.has("normal") or wall.size() != 7:
		return
	if saved.position.distance_to(Vector3(8, 0, 1.8)) > 0.002:
		return
	if wall.normal.distance_to(Vector3(0, 0, -1)) > 0.002:
		return
	if not probe.is_colliding() or probe.get_collider() != $Center:
		return
	if probe.get_collider_rid() != $Center.get_rid() or probe.get_collider_shape() != 0:
		return
	if probe.get_collision_face_index() != -1:
		return
	if probe.get_collision_point().distance_to(wall.position) > 0.002:
		return
	if probe.get_collision_normal().distance_to(wall.normal) > 0.002:
		return
	probe.force_raycast_update()
	if probe.is_colliding() or probe.get_collider() != null:
		return
	if probe.get_collision_point().distance_to(wall.position) > 0.002:
		return
	$Pivot.position = Vector3(23.07, 0, 0)
	probe.force_raycast_update()
	if probe.get_collider() != $Sides or probe.get_collider_shape() != 1:
		return
	if nearest.get_collider() != $Sensor and tick > 1:
		return
	# One compound with a one-sided triangle, a two-sided triangle and a height map.
	# Keep changing the direction and flags on the same parameters.
	var face_query := PhysicsRayQueryParameters3D.new()
	face_query.collision_mask = 8
	var underside := $Underside as RayCast3D
	for i in 3:
		var pos := Vector3(40 + i * 4, 1, 0.2)
		face_query.from = pos
		face_query.to = pos - Vector3(0, 2, 0)
		face_query.hit_back_faces = false
		var front := space.intersect_ray(face_query)
		if front.is_empty() or front.shape != i or front.normal.y < 0.99:
			return
		if front.face_index != (expected_hill if i == 2 else expected_face):
			return
		face_query.from = face_query.to
		face_query.to = pos
		if not space.intersect_ray(face_query).is_empty():
			return
		face_query.hit_back_faces = true
		var back := space.intersect_ray(face_query)
		underside.position = face_query.from
		underside.force_raycast_update()
		if underside.is_colliding() == back.is_empty():
			return
		if i == 0:
			if not back.is_empty():
				return
		elif back.is_empty() or back.shape != i or back.normal.y > -0.99:
			return
		elif underside.get_collision_face_index() != back.face_index or underside.get_collider_shape() != i:
			return
	checks += 1
