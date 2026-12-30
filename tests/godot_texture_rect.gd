extends SceneTree

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var dest := OS.get_cmdline_user_args()[0]
	if change_scene_to_file("res://main.tscn") != OK:
		quit(1)
		return
	await scene_changed
	for state in ["normal", "adjusted"]:
		if state == "adjusted":
			current_scene.get_node("Caption").pressed.emit()
		await RenderingServer.frame_post_draw
		var image := root.get_texture().get_image()
		if image.save_png(dest.path_join("godot-" + state + ".png")) != OK:
			quit(1)
			return
	quit()
