extends SceneTree
# Oráculo executado na cópia importada do projeto oficial.
func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var world = load("res://world.tscn").instantiate()
	root.add_child(world)
	var player = world.get_node("Player")
	var trace := []
	for i in range(721):
		await physics_frame
		if i % 60 == 0:
			trace.append([player.position.x, player.position.y, player.is_on_floor()])
	print("C3D_ORACLE ", JSON.stringify(trace))
	quit()
