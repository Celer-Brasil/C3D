extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene = load("res://world.tscn").instantiate()
	root.add_child(scene)
	for i in 80:
		await physics_frame
	var ids = scene.spawn_pair()
	for i in 10:
		await physics_frame
	var custom = scene.get_node("Custom")
	var mass = scene.get_node("Mass3")
	var scan2 = scene.get_node("Scan2")
	var scan3 = scene.get_node("Scan3")
	var rest2 = scene.rest2()
	var rest3 = scene.rest3()
	print("PROBE ", JSON.stringify({
		"point2":rest2.point.x,"point3":rest3.point.x,
		"vx2":rest2.linear_velocity.x,"vy2":rest2.linear_velocity.y,
		"vx3":rest3.linear_velocity.x,"vy3":rest3.linear_velocity.y,"vz3":rest3.linear_velocity.z,
		"normal2":rest2.normal.x,"normal3":rest3.normal.x,
		"lifetime": scene.check_pair(ids), "resources": scene.test_resources(), "motion": scene.test_motion(), "reuse": scene.test_reuse(), "pairs": scene.test_pairs(),
		"shape2": scene.test_shape(), "shape3": scene.test_direct3(), "rid": scene.test_rid(),
		"entered": scene.entered, "exited": scene.exited, "query": scene.query(),
		"scan2": scan2.get_collider(0).name, "scan3": scan3.get_collider(0).name,
		"shape": scan2.get_collider_shape(0),
		"inside": scene.get_node("RayInside").get_collision_normal().length(),
		"x": custom.position.x, "y": custom.position.y, "calls": custom.calls,
		"mx": mass.position.x, "my": mass.position.y
	}))
	quit()
