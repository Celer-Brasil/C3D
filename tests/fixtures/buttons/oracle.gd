extends SceneTree

func _initialize():
	call_deferred("run")

func run():
	var game = load("res://main.tscn").instantiate()
	root.add_child(game)
	await process_frame
	var key = game.get_node("Key")
	for mode in range(8):
		if mode == 1:
			key.action_mode = BaseButton.ACTION_MODE_BUTTON_PRESS
		if mode == 2:
			key.action_mode = BaseButton.ACTION_MODE_BUTTON_RELEASE
			key.toggle_mode = true
		if mode == 4:
			key.disabled = true
		if mode == 5:
			key.disabled = false
			key.set_pressed_no_signal(true)
		game.trace.append(str(mode))
		# A S31 só envia toques: sem dedo não há ponteiro nem hover. O oráculo
		# emula a tela de toque, não um mouse parado sobre o botão.
		for down in [true,false]:
			var event := InputEventScreenTouch.new()
			event.position = Vector2(56,56) if mode == 7 and not down else Vector2(12,12)
			event.index = 0
			event.pressed = down
			root.push_input(event, true)
			game.sample()
			if mode == 6 and down:
				key.disabled = true
				game.sample()
			if mode == 6 and not down:
				key.disabled = false
			if mode == 7 and down:
				var motion := InputEventScreenDrag.new()
				motion.position = Vector2(56,56)
				motion.index = 0
				root.push_input(motion, true)
				game.sample()
	print("TRACE ", JSON.stringify(game.trace))
	quit()
