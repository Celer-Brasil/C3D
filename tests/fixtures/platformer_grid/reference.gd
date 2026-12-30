extends SceneTree

func _initialize() -> void:
	run.call_deferred()

func run() -> void:
	var level := load("res://level.tscn").instantiate() as Node3D
	root.add_child(level)
	var player := level.get_node("Cubio") as CharacterBody3D
	var grid := level.get_node("GridMap") as GridMap
	await physics_frame
	var space := grid.get_world_3d().direct_space_state
	var wall := "--wall" in OS.get_cmdline_user_args()
	var cells := [] if wall else grid.get_used_cells()
	cells.sort()
	for cell in cells:
		var p := grid.to_global(grid.map_to_local(cell))
		p.x += 0.132
		p.z += 0.214
		var query := PhysicsRayQueryParameters3D.create(p + Vector3.UP * 1.75, p + Vector3.DOWN * 1.75, 0xffffffff, [player.get_rid()])
		var hit := space.intersect_ray(query)
		var shape := grid.mesh_library.get_item_name(grid.get_cell_item(cell))
		print("CELL ", JSON.stringify([shape,p.x,p.y,p.z,hit.position.y if hit else null]))
	for tick in range(1451 if wall else 801):
		if tick % 50 == 0:
			var p := player.position
			print("POSITION ", JSON.stringify([tick,p.x,p.y,p.z,int(player.is_on_floor())]))
		if tick == 150:
			Input.action_press("jump")
			Input.action_press("move_forward")
		if tick == (1240 if wall else 420):
			Input.action_release("jump")
			Input.action_release("move_forward")
		if not wall and tick == 660:
			Input.action_press("reset_position")
		if tick == 670:
			Input.action_release("reset_position")
		await physics_frame
	quit()
