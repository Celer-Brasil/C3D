extends SceneTree

# Run outside the game so the reference capture never reaches the exported app.
func _initialize() -> void:
	call_deferred("_capture")


func _capture() -> void:
	if change_scene_to_file("res://main.tscn") != OK:
		quit(1)
		return
	await scene_changed
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	var args := OS.get_cmdline_user_args()
	var result := image.save_png(args[0])
	if result == OK and args.size() > 1:
		current_scene.get_node("Route").button_pressed = true
		if args.size() > 2:
			await RenderingServer.frame_post_draw
			result = root.get_texture().get_image().save_png(args[2])
			if result != OK:
				quit(result)
				return
		current_scene.get_node("Sail").pressed.emit()
		await RenderingServer.frame_post_draw
		result = root.get_texture().get_image().save_png(args[1])
	quit(result)
