extends SceneTree

func _initialize() -> void:
	call_deferred("_drive")

func action(name: StringName) -> void:
	for down in [true, false]:
		var event := InputEventAction.new()
		event.action = name
		event.pressed = down
		root.push_input(event, true)

func _drive() -> void:
	var menu: Control = load("res://car_select/car_select.tscn").instantiate()
	root.add_child(menu)
	Input.action_press("accelerate")
	var cars := ["MiniVan", "TrailerTruck", "TowTruck"]
	for trial in cars.size():
		await process_frame
		menu.get_node("%Night").button_pressed = true
		menu.get_node("CarContainer/" + cars[trial]).pressed.emit()
		RenderingServer.force_draw(false)
		await process_frame
		var town: Node3D = menu.town
		var car: VehicleBody3D = town.get_node("InstancePos/car/Body")
		var cam: Camera3D = car.get_node("CameraBase/Camera3D")
		var lamp: SpotLight3D = car.get_node("HeadlightL")
		for tick in Engine.physics_ticks_per_second:
			await physics_frame
		await process_frame
		var p := car.global_position
		print("VEHICLE ", trial, " ", p.x, " ", p.y, " ", p.z, " ", cam.fov)
		assert(lamp.visible and lamp.light_energy == 2.0)
		action(&"toggle_headlights")
		var current := get_processed_tweens()
		for t in current:
			t.pause()
		for i in range(1, 6):
			for t in current:
				if t.is_valid():
					t.custom_step(0.05)
			print("FADE ", trial, " ", i, " ", lamp.light_energy, " ", int(lamp.visible))
		for i in 3:
			action(&"cycle_camera")
			if i < 2:
				var marker := car.get_node("InteriorCameraPosition" if i == 0 else "TopDownCameraPosition") as Node3D
				assert(cam.global_transform.is_equal_approx(marker.global_transform))
			print("CAMERA ", trial, " ", cam.camera_type, " ", int(cam.top_level))
		town.get_node("%Back").pressed.emit()
		await process_frame
	# Compare by simulation step, independent of presentation rate.
	menu.get_node("CarContainer/MiniVan").pressed.emit()
	RenderingServer.force_draw(false)
	await process_frame
	var van: VehicleBody3D = menu.town.get_node("InstancePos/car/Body")
	var shell := van.get_node("Body") as MeshInstance3D
	var vertices := {}
	for surface in shell.mesh.get_surface_count():
		for v in shell.mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]:
			vertices[v] = true
	var ray := PhysicsRayQueryParameters3D.new()
	ray.exclude = [van.get_rid()]
	var space := van.get_world_3d().direct_space_state
	for frame in 95:
		for step in 8:
			await physics_frame
		var position := van.global_position
		print("ROUTE ", frame, " ", position.x, " ", position.y, " ", position.z)
		var gap := INF
		for v: Vector3 in vertices:
			var point := shell.global_transform * v
			ray.from = point + Vector3.UP
			ray.to = point + 4.0 * Vector3.DOWN
			var hit := space.intersect_ray(ray)
			if not hit.is_empty():
				gap = minf(gap, point.y - hit.position.y)
		print("SHELL ", frame, " ", gap)
		var index := 0
		for wheel in van.get_children():
			if wheel is VehicleWheel3D:
				print("HUB ", frame, " ", index, " ", wheel.global_position.y, " ", int(wheel.is_in_contact()))
				if wheel.is_in_contact():
					var hit: Vector3 = wheel.get_contact_point()
					var normal: Vector3 = wheel.get_contact_normal()
					var tire := INF
					for mesh in wheel.get_children():
						if mesh is MeshInstance3D:
							for surface in mesh.mesh.get_surface_count():
								for v in mesh.mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]:
									tire = minf(tire, normal.dot(mesh.global_transform * v - hit))
					print("TIRE ", frame, " ", index, " ", tire)
				index += 1
	menu.town.get_node("%Back").pressed.emit()
	await process_frame
	Input.action_release("accelerate")
	menu.queue_free()
	for i in 16:
		OS.delay_msec(10)
		await process_frame
	quit()
