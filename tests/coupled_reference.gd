extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene = load("res://world.tscn").instantiate()
	var args := OS.get_cmdline_user_args()
	if args.size() == 3 and args[0] == "--first-swap":
		scene.set("first_swap", int(args[1]))
		scene.set("gap", int(args[2]))
	root.add_child(scene)
	for tick in range(1,61):
		await physics_frame
		await process_frame
		assert(scene.tick == tick)
		var state = {}
		for b in scene.get_children():
			if b is RigidBody2D:
				state[b.name] = [b.position.x,b.position.y,b.linear_velocity.x,b.linear_velocity.y,
					b.rotation,b.angular_velocity]
			elif b is RigidBody3D:
				state[b.name] = [b.position.x,b.position.y,b.position.z,
					b.linear_velocity.x,b.linear_velocity.y,b.linear_velocity.z,
					b.rotation.x,b.rotation.y,b.rotation.z,
					b.angular_velocity.x,b.angular_velocity.y,b.angular_velocity.z]
		print("STEP ", JSON.stringify(state))
	quit()
