extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func touch(x: int, y: int, kind: int) -> void:
	var event: InputEvent
	if kind == 2:
		event = InputEventScreenDrag.new()
	else:
		event = InputEventScreenTouch.new()
		event.pressed = kind == 1
	event.position = Vector2(x, y - 12) * (1152.0 / 1024.0)
	root.push_input(event, true)

func run() -> void:
	root.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
	var level := load("res://game.tscn").instantiate() as Node3D
	# Unpaced headless runs finish faster than the dummy audio driver.
	for sound in level.find_children("*", "AudioStreamPlayer3D", true, false) + level.find_children("*", "AudioStreamPlayer", true, false):
		sound.stream = null
	root.add_child(level)
	var hud := level.get_node("TouchScreenUI") as CanvasLayer
	var stick := hud.get_node("Virtual Joystick")
	# The headless display has no physical touchscreen.
	hud.show()
	stick.show()
	var player := level.get_node("Player") as CharacterBody3D
	var rig := player.get_node("Player/Skeleton/Skeleton3D") as Skeleton3D
	await physics_frame
	for tick in range(601):
		if tick % 10 == 0:
			var p := player.position
			var c := player.get_node("Target/Camera3D").global_position as Vector3
			var bullet := level.get_node_or_null("Bullet") as RigidBody3D
			var q := bullet.position if bullet else Vector3.ZERO
			var data := [tick,p.x,p.y,p.z,int(player.is_on_floor()),c.x,c.y,c.z,int(bullet != null),q.x,q.y,q.z]
			for joint in ["head","l-forearm","r-foot"]:
				var v := rig.to_global(rig.get_bone_global_pose(rig.find_bone(joint)).origin)
				data.append_array([v.x,v.y,v.z])
			data.append(player.coins)
			print("TRACE ", JSON.stringify(data))
		match tick:
			120: touch(133, 359, 1)
			180:
				touch(133, 359, 0)
				Input.action_press("move_forward")
				Input.action_press("jump")
			260:
				Input.action_release("move_forward")
				Input.action_release("jump")
			300: Input.action_press("shoot")
			310: Input.action_release("shoot")
		await physics_frame
	for sample in [[14, 355, 1], [14, 355, 0], [133, 448, 1], [133, 414, 2],
			[42, 448, 2], [482, 430, 2], [151, 495, 2], [151, 495, 0]]:
		touch(sample[0], sample[1], sample[2])
		var v := Input.get_vector("move_left", "move_right", "move_forward", "move_back")
		var tip := stick.get_node("Base/Tip") as TextureRect
		print("STICK ", JSON.stringify([stick.output.x, stick.output.y, tip.position.x,
			tip.position.y, tip.modulate.r8, v.x, v.y, stick._touch_index]))
	quit()
