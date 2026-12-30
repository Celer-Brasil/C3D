extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func run() -> void:
	var level := load("res://level.tscn").instantiate() as Node3D
	root.add_child(level)
	var hero := level.get_node("Cubio") as CharacterBody3D
	var cam := hero.get_node("Target/Camera3D") as Camera3D
	var lift := level.get_node("Elevator1") as CharacterBody3D
	var bridge := level.get_node("Elevator2") as CharacterBody3D
	for tick in 1441:
		await physics_frame
		if tick in [120,168,192,280,480,800,960,1144,1400]:
			var p := hero.position
			var eye := cam.global_position
			print("CUBIO ", JSON.stringify([tick,p.x,p.y,p.z,eye.x,eye.y,eye.z,lift.position.y,bridge.position.x,int(hero.is_on_floor()),int(hero.get_node("WinText").visible)]))
		if tick == 120:
			Input.action_press("jump")
			Input.action_press("move_forward")
		if tick == 192:
			Input.action_release("move_forward")
			Input.action_release("jump")
		if tick == 336:
			Input.action_press("reset_position")
		if tick == 344:
			Input.action_release("reset_position")
		# Set up contacts with both moving platforms and the finish area.
		if tick == 440 or tick == 840 or tick == 1360:
			hero.velocity = Vector3.ZERO
			if tick == 1360:
				hero.position = Vector3(0,14.25,3)
			else:
				hero.position = (lift if tick == 440 else bridge).position + Vector3.UP * 0.96
	quit()
