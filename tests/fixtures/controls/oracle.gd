extends SceneTree

func _initialize():
	call_deferred("run")

func run():
	var game = load("res://main.tscn").instantiate()
	root.add_child(game)
	game.manual()
	for type in [InputEventKey, InputEventJoypadButton, InputEventMouseButton]:
		for down in [true, false]:
			var event = type.new()
			event.pressed = down
			if event is InputEventKey:
				event.keycode = KEY_SPACE
				event.physical_keycode = KEY_SPACE
			elif event is InputEventJoypadButton:
				event.button_index = JOY_BUTTON_A
			else:
				event.button_index = MOUSE_BUTTON_LEFT
				event.position = Vector2(100, 100)
			Input.parse_input_event(event)
			Input.flush_buffered_events()
			await process_frame
			await process_frame
	for value in [96, 50, -127, 0]:
		var motion := InputEventJoypadMotion.new()
		motion.axis = JOY_AXIS_LEFT_X
		motion.axis_value = value / 127.0
		Input.parse_input_event(motion)
		Input.flush_buffered_events()
		await process_frame
		game.axes()
	print("TRACE ", JSON.stringify(game.trace))
	quit()
