extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene = load("res://world.tscn").instantiate()
	root.add_child(scene)
	var car = scene.get_node("Car")
	var wheel = scene.get_node("Car/Wheel0")
	for i in range(1,181):
		await physics_frame
		await process_frame
		assert(scene.tick == i)
		if i < 75:
			continue
		print("ADV ",JSON.stringify({
			"server":scene.verify_cloth(),"cloth":scene.get_node("Cloth").get_point_transform(8).y,"pin":scene.get_node("Cloth").get_point_transform(0).y,
			"tick":scene.tick,"floor":scene.get_node("Ball").position.y, "bone2":scene.get_node("Rig2/Bone2").position.y,
			"feet2":scene.get_node("Feet2").position.y, "feet3":scene.get_node("Feet3").position.y,
			"bone3":scene.get_node("Rig/Simulation/Bone3").global_position.y,
			"arm":scene.get_node("Arm").get_hit_length(),"tip":scene.get_node("Arm/Tip").global_position.z,
			"car_y":car.position.y,"car_z":car.position.z,"speed":car.linear_velocity.z,
			"contact":wheel.is_in_contact(),"rpm":wheel.get_rpm()
		}))
	quit()
