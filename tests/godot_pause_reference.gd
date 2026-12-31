extends SceneTree

func _initialize():
	call_deferred("test")

func snapshot(label):
	var rows := []
	for path in ["Game", "Menu/Inherited", "Menu/Running", "Off", "Off/Overlay"]:
		var n = current_scene.get_node(path)
		rows.append([int(n.idle_count > 0), int(n.physics_count > 0),
				int(n.inputs > 0), int(n.unhandled > 0), int(n.weight >= 0.99)])
		n.idle_count = 0
		n.physics_count = 0
		n.inputs = 0
		n.unhandled = 0
	var s = current_scene
	print("PAUSE ", label, " ", JSON.stringify([s.status(), s.timeouts, s.game_clock,
			s.menu_clock, int(s.progress >= 0.99), int(s.blocked >= 0.99), rows]))

func press():
	var event = InputEventScreenTouch.new()
	event.position = Vector2(300, 280)
	event.pressed = true
	root.push_input(event, true)
	event.pressed = false
	root.push_input(event, true)

func test():
	change_scene_to_file("res://world.tscn")
	await scene_changed
	current_scene._pause()
	var height = current_scene.get_node("Rig/Ball").position.y
	press()
	for i in 18:
		await process_frame
	if not is_equal_approx(height, current_scene.get_node("Rig/Ball").position.y):
		quit(1)
		return
	snapshot("paused")
	current_scene._resume()
	press()
	for i in 18:
		await process_frame
	if current_scene.get_node("Rig/Ball").position.y >= height - 0.1:
		quit(2)
		return
	snapshot("running")
	current_scene.switch_modes()
	press()
	for i in 18:
		await process_frame
	snapshot("switched")
	var ball = current_scene.get_node("Rig/Ball")
	var probe = current_scene.get_node("Probe")
	for option in 3:
		current_scene.disable_ball(option)
		var y = ball.position.y
		for i in 12:
			await physics_frame
		var fell = ball.position.y < y - 0.1
		var hit = probe.is_colliding()
		var stopped = ball.position.y
		current_scene.enable_ball()
		for i in 5:
			await physics_frame
		print("PAUSE body", option, " ", JSON.stringify([int(fell), int(hit),
				int(probe.is_colliding()), int(ball.position.y < stopped)]))
	quit()
