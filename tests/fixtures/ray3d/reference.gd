extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func run() -> void:
	var stage := load("res://world.tscn").instantiate() as Node3D
	root.add_child(stage)
	var cam := stage.get_node("Hero/Target/Camera") as Camera3D
	for i in 22:
		await physics_frame
		if stage.tick >= 1 and stage.tick <= 20:
			var p := cam.global_position
			print("RAY ", JSON.stringify([stage.tick, stage.checks, p.x, p.y, p.z]))
	quit()
