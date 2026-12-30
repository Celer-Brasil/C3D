extends SceneTree

func _initialize() -> void:
	call_deferred("_drive")

func _drive() -> void:
	var scene: Node = load("res://road.tscn").instantiate()
	root.add_child(scene)
	var car: VehicleBody3D = scene.get_node("Car/Body")
	var wheel: VehicleWheel3D = car.get_node("Wheel1")
	var rate := Engine.physics_ticks_per_second
	Input.action_press("accelerate")
	for i in 6 * rate:
		await physics_frame
		if i == rate:
			Input.action_press("turn_left")
		if i == rate * 14 / 10:
			Input.action_release("turn_left")
		if i == 2 * rate:
			Input.action_press("reverse")
		if (i + 1) % (rate / 2):
			continue
		await process_frame
		var p := car.global_position
		var v := car.linear_velocity
		var grounded := 0
		for child in car.get_children():
			if child is VehicleWheel3D and child.is_in_contact():
				grounded += 1
		print("REF ", (i + 1) * 60 / rate, " ", p.x, " ", p.y, " ", p.z, " ", v.x,
			" ", v.y, " ", v.z, " ", car.steering, " ", car.engine_force, " ", grounded,
			" ", wheel.get_rpm())
	quit()
