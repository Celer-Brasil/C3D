extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene: Node = load("res://world.tscn").instantiate()
	root.add_child(scene)
	var ticks := Engine.physics_ticks_per_second
	var samples := []
	for i in range(1,3*ticks+1):
		await physics_frame
		if i % (ticks / 2) != 0:
			continue
		# Read after the final physics callback, like the exported render tree.
		await process_frame
		var sample := {"hits": scene.hits, "y": scene.get_node("Ball").position.y}
		if scene.has_node("Door"):
			sample.angle = scene.get_node("Door").rotation.y
		if scene.has_node("Ray"):
			var collider = scene.get_node("Ray").get_collider()
			sample.ray = collider.name if collider else ""
		if scene.has_node("Player"):
			sample.floor = scene.get_node("Player").is_on_floor()
			sample.player_y = scene.get_node("Player").position.y
		samples.append(sample)
	print("C3D_REFERENCE ", JSON.stringify({"ticks": ticks, "samples": samples}))
	quit()
