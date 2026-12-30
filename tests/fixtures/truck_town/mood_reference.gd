extends SceneTree
func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	root.size = Vector2i(1024,600)
	var game = load("res://main.tscn").instantiate()
	root.add_child(game)
	await process_frame
	await process_frame
	game.sample()
	for key in ["Night", "Night", "SDFGI", "Sunrise", "SDFGI"]:
		var pos: Vector2 = game.get_node("%" + key).get_global_rect().get_center()
		for down in [true, false]:
			var event := InputEventMouseButton.new()
			event.position = pos
			event.global_position = pos
			event.button_index = MOUSE_BUTTON_LEFT
			event.pressed = down
			root.push_input(event, true)
		game.sample()
	game.get_node("%Day").button_pressed = true
	game.sample()
	print("TRACE ", JSON.stringify(game.trace))
	quit()
