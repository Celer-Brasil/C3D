extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func run() -> void:
	seed(123)
	var level := load("res://level.tscn").instantiate() as Node3D
	root.add_child(level)
	var player := level.get_node("Cubio") as RigidBody3D
	var probe := player.get_node("ShapeCast3D") as ShapeCast3D
	var initial := level.get_child_count()
	for tick in 541:
		await physics_frame
		if tick in [60,120,132,144,156,180,204,240,264,300,360,420,540]:
			var p := player.position
			print("RIGID ", JSON.stringify([tick,p.x,p.y,p.z,player.linear_velocity.y,int(probe.is_colliding()),level.get_child_count()-initial]))
		if tick == 120:
			Input.action_press("jump")
			Input.action_press("move_forward")
		if tick == 132:
			Input.action_release("jump")
			Input.action_release("move_forward")
		if tick == 360:
			Input.action_press("reset_position")
		if tick == 372:
			Input.action_release("reset_position")
	quit()
