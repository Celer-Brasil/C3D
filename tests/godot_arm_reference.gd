extends SceneTree

func _initialize():
	call_deferred("run")

func run():
	root.size = Vector2i(1024, 600)
	change_scene_to_file("res://world.tscn")
	await scene_changed
	var scene = current_scene
	for i in 11:
		scene.change(i)
		for j in 5:
			await physics_frame
		var camera = scene.get_node("Rig/Boom/Camera")
		var pos = camera.global_position
		var row := [scene.hit(), pos.x, pos.z, scene.get_node("Rig/Boom/Follow").position.z]
		for path in ["Ball", "Box", "Ray"]:
			row.append(scene.get_node(path).get_hit_length())
			row.append(scene.get_node(path + "/Point").position.z)
		print("ARM ", i, " ", JSON.stringify(row))
	quit()
