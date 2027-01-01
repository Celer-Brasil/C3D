extends SceneTree
## Detached slice of the east terrace. Compare the exported leaf with Fence3D's Tween.
func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var args := OS.get_cmdline_user_args()
	var exporter = load(args[0]+"/examples/godot/addons/c3d/exporter.gd").new()
	var scene := Node3D.new()
	scene.name = "Socalco"
	var world = load("res://world.tscn").instantiate()
	var center := Vector3(13.6,46.87,96.6)
	for key in ["Terrain","Grass","Elements","Fences/portao-socalco-e","Fences/cerca-e-sul-w","Fences/cerca-e-sul-e"]:
		var item = world.get_node(key)
		item.owner = null
		item.get_parent().remove_child(item)
		scene.add_child(item)
		if key=="Terrain":
			item.set_meta("c3d_center",center)
		elif key.begins_with("Fences/"):
			item.position-=center
	world.free()
	var rig = load("res://game/hero/camera_rig.tscn").instantiate()
	rig.position.z = 2.45
	rig.explore = Vector4(5.05,-.2,.8,0)
	rig.get_node("Orbit").set_meta("c3d_deadzone",1.2)
	rig.get_node("Orbit").rotation.x = -.42
	scene.add_child(rig)
	scene.add_child(DirectionalLight3D.new())
	load(args[0]+"/tests/vael_actors.gd").hero(scene,Vector3(0,0,2.45),405)
	scene.set_meta("c3d_exclude_autoloads",["VaelDebug","Game"])
	var gate = scene.get_node("portao-socalco-e")
	var original: Callable = gate.ground
	var data: Dictionary = exporter.extract(scene)
	assert(gate.ground==original)
	if not exporter.errors.is_empty():
		print(exporter.errors)
		quit(1)
		return
	var file := FileAccess.open(args[1],FileAccess.WRITE)
	file.store_string(JSON.stringify(data,"",true,true))
	file.close()
	scene.remove_child(gate)
	scene.free()
	root.add_child(gate)
	gate.leaf=Node3D.new()
	gate.add_child(gate.leaf)
	file=FileAccess.open(args[1]+".angles",FileAccess.WRITE)
	for target in [102.,0.,102.]:
		gate.swing(target)
		gate.motion.pause()
		for i in (7 if target==102. and gate.open_degrees>0 else 17):
			gate.motion.custom_step(1./30.)
			file.store_line(str(gate.open_degrees))
	file.close()
	quit()
