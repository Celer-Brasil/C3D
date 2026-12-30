extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func measure_center(body: RigidBody3D) -> void:
	var state := PhysicsServer3D.body_get_direct_state(body.get_rid())
	var center := state.center_of_mass_local
	print("CENTER ", JSON.stringify([center.x, center.y, center.z]))

func run() -> void:
	var level := load("res://game.tscn").instantiate() as Node3D
	for sound in level.find_children("*", "AudioStreamPlayer3D", true, false) + level.find_children("*", "AudioStreamPlayer", true, false):
		sound.stream = null
	root.add_child(level)
	var enemies := level.get_node("Enemies")
	var fighter := enemies.get_child(0) as RigidBody3D
	var anim := fighter.get_node("Enemy/AnimationPlayer") as AnimationPlayer
	var pivot := fighter.get_node("Enemy/Skeleton") as Node3D
	var attack := "--attack" in OS.get_cmdline_user_args()
	await physics_frame
	for tick in 501:
		if tick == 5:
			measure_center(fighter)
		if tick % 5 == 0:
			if not is_instance_valid(fighter):
				print("FREED ", tick)
				break
			var p := fighter.global_position
			var v := fighter.linear_velocity
			var row := [tick,p.x,p.y,p.z,v.x,v.y,v.z,pivot.rotation.y,anim.current_animation,
				int(fighter.axis_lock_angular_x),fighter.collision_layer,int(fighter.get_node("Enemy").visible)]
			print("TRACE ",JSON.stringify(row))
			if not attack:
				var positions := [tick]
				for body: RigidBody3D in enemies.get_children():
					var q := body.global_position
					positions.append_array([q.x,q.y,q.z])
				print("PATROL ",JSON.stringify(positions))
		if attack:
			match tick:
				20: Input.action_press("move_forward")
				50:
					Input.action_release("move_forward")
					Input.action_press("shoot")
				55: Input.action_release("shoot")
		await physics_frame
	if not attack:
		for disabled in [true, false]:
			fighter.get_node("Sphere1").set_deferred("disabled", disabled)
			await physics_frame
			await physics_frame
			measure_center(fighter)
	quit()
