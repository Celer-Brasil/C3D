extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func run() -> void:
	var level := load("res://game.tscn").instantiate() as Node3D
	for sound in level.find_children("*", "AudioStreamPlayer3D", true, false) + level.find_children("*", "AudioStreamPlayer", true, false):
		sound.stream = null
	root.add_child(level)
	var player := level.get_node("Player") as CharacterBody3D
	var coins := level.get_node("Coins")
	var shot := load("res://player/bullet/bullet.tscn").instantiate() as RigidBody3D
	if shot.has_node("OmniLight3D"):
		shot.freeze = true
		root.add_child(shot)
		var anim := shot.get_node("AnimationPlayer") as AnimationPlayer
		anim.play("life")
		for t in [0.0, 0.25, 0.75, 1.0, 1.25, 1.5, 1.75]:
			anim.seek(t, true)
			var mesh := shot.get_node("Sphere") as MeshInstance3D
			var light := shot.get_node("OmniLight3D") as OmniLight3D
			print("SHOT ", JSON.stringify([t, mesh.scale.x, light.omni_range, mesh.visible]))
	shot.free()
	# Sample the actual packed clip on two copies with independent phases.
	for sample in 5:
		for index in 2:
			var coin := coins.get_child(index)
			var anim := coin.get_node("Animation") as AnimationPlayer
			anim.seek(fposmod(0.125 + 0.5 * sample if index == 0 else 0.625, 2.0), true)
			var pose := (coin.get_node("Circle") as Node3D).global_transform
			var row := [sample, index]
			for v in [pose.origin, pose.basis.x, pose.basis.y, pose.basis.z]:
				row.append_array([v.x, v.y, v.z])
			print("POSE ", JSON.stringify(row))
	for index in 2:
		(coins.get_child(index).get_node("Animation") as AnimationPlayer).seek(0, true)
	for i in 94:
		await physics_frame
	var seen := {}
	for coin in coins.get_children():
		player.velocity = Vector3.ZERO
		player.global_position = coin.global_position
		for i in 12:
			await physics_frame
		var hidden := []
		for c in coins.get_children():
			if c.get_node("CPUParticles3D").emitting and not seen.has(c.name):
				seen[c.name] = true
				print("BURST ", coin.name, " ", c.name)
			if not c.get_node("Circle").visible:
				hidden.append(c.name)
		print("COIN ", coin.name, " ", player.get("coins"), " ", player.get_node("%CoinCount").text, " ", ",".join(hidden))
	quit()
