# Reference against the original Godot scene tree, without the C3D renderer.
extends SceneTree

func _initialize() -> void:
	call_deferred("play")

func play() -> void:
	for level in [1, 2]:
		if change_scene_to_file("res://Levels/main_menu_level.tscn") != OK:
			quit(1)
			return
		await scene_changed
		current_scene.find_child("PlayButton").pressed.emit()
		var button := current_scene.find_child("Level%dButton" % level) as Button
		if not button.is_visible_in_tree():
			quit(2)
			return
		button.pressed.emit()
		await scene_changed
		for i in 90:
			await physics_frame
		var ball = current_scene.get_node("Environment/Player/Marble")
		var start: Vector3 = ball.global_position
		var grounded: bool = ball.grounded
		Input.action_press("jump")
		await physics_frame
		Input.action_release("jump")
		for i in 14:
			await physics_frame
		var rise: float = ball.global_position.y - start.y
		Input.action_press("forward")
		for i in 27:
			await physics_frame
		Input.action_release("forward")
		var travel: float = start.z - ball.global_position.z
		var coins = current_scene.get_node("LevelManager").max_coins
		print("MARBLE %d %f %f %f %d" % [level, start.y, rise, travel, coins])
		if not grounded or rise < 0.5 or travel < 0.15 or coins != level * 2:
			quit(3)
			return
	quit(0)
