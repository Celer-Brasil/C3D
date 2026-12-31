extends SceneTree

# Referência do Godot para os controles padrões: captura e retângulos, antes e depois do estado alterado.
func _initialize() -> void:
	call_deferred("_capture")


func _capture() -> void:
	if change_scene_to_file("res://main.tscn") != OK:
		quit(1)
		return
	await scene_changed
	await RenderingServer.frame_post_draw
	var args := OS.get_cmdline_user_args()
	var result := root.get_texture().get_image().save_png(args[0])
	var rects := {}
	for node in current_scene.find_children("*", "Control", true, false):
		rects[str(current_scene.get_path_to(node))] = [node.global_position.x, node.global_position.y, node.size.x, node.size.y]
	var out := FileAccess.open(args[1], FileAccess.WRITE)
	out.store_string(JSON.stringify(rects))
	out.close()
	current_scene.get_node("Frame/Menu/Sound").button_pressed = true
	current_scene.get_node("Frame/Menu/Vibration").button_pressed = true
	current_scene.get_node("Frame/Menu/Volume").value = 25
	await RenderingServer.frame_post_draw
	result = root.get_texture().get_image().save_png(args[2])
	quit(result)
