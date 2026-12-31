extends SceneTree

func _initialize():
	call_deferred("run")

func run():
	change_scene_to_file("res://main.tscn")
	await scene_changed
	var rows := []
	for option in range(-1, 5):
		if option >= 0:
			current_scene.change(option)
		for i in 6:
			await physics_frame
		rows.append([current_scene.enters, current_scene.exits, current_scene.status()])
	print("TRACE ", JSON.stringify(rows))
	quit()
