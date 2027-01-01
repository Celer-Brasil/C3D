extends SceneTree
## Reference the same reach as VaelGo tests/river.gd. Initialize the 64² patch
## with the actual game controller, then hold the collar of the 9² crop fixed.
func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var scene := Node3D.new()
	scene.name = "Rio"
	scene.set_meta("c3d_exclude_autoloads", ["VaelDebug","Game"])
	var world = load("res://world.tscn").instantiate()
	var terrain = world.get_node("Terrain")
	var river = world.get_node("Shallows")
	for item in [terrain,river]:
		item.owner = null
		world.remove_child(item)
		scene.add_child(item)
	world.free()
	terrain.set_meta("c3d_center",Vector3(55.5,42.,207.5))
	var camera := Camera3D.new()
	camera.position = Vector3(0,3,2.5)
	camera.rotation.x = -1.
	scene.add_child(camera)
	var exporter = load(args[0]+"/examples/godot/addons/c3d/exporter.gd").new()
	var data: Dictionary = exporter.extract(scene)
	if not exporter.errors.is_empty():
		printerr(exporter.errors)
		scene.free()
		quit(1)
		return
	var file := FileAccess.open(args[1],FileAccess.WRITE)
	file.store_string(JSON.stringify(data,"",true,true))
	file.close()
	terrain.field = exporter.bridge.field
	river.terrain = terrain
	river.update_grid(Vector2(56.,208.),true)
	var bed := PackedFloat32Array()
	var values := PackedVector3Array()
	for z in 9:
		for x in 9:
			bed.append(terrain.field.surface(51.5+x,203.5+z).ground-42.)
			values.append(river.patch.grid.sample(27+x,27+z))
	var ref := ShallowWater3D.new()
	if not ref.initialize(9,1.,bed,values,true):
		quit(1)
		return
	file = FileAccess.open(args[1]+".water",FileAccess.WRITE)
	for tick in 91:
		for z in 9:
			for x in 9:
				var v: Vector3 = ref.grid.sample(x,z)
				file.store_float(v.x)
				file.store_float(v.y)
				file.store_float(v.z)
		ref.grid.step(1./30.)
	file.close()
	ref.free()
	scene.free()
	quit()
