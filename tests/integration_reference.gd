extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene = load("res://world.tscn").instantiate()
	root.add_child(scene)
	for i in Engine.physics_ticks_per_second:
		await physics_frame
		await process_frame
		assert(scene.tick == i + 1)
		var sample = {}
		for body in scene.get_children():
			if body.name.begins_with("Free") or body.name.begins_with("Load"):
				if body.get_script():
					assert(body.calls == scene.tick)
				var spin = body.angular_velocity if body is RigidBody2D else body.angular_velocity.z
				sample[body.name] = [body.position.x,body.position.y,body.linear_velocity.x,body.linear_velocity.y,spin]
			elif body.name.begins_with("Rotor"):
				sample[body.name] = [body.angular_velocity]
		print("REF ",JSON.stringify(sample))
	quit()
