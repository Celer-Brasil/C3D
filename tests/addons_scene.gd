extends SceneTree
## Exercise real scripts, serialisation and a fresh export without running _ready.
func _initialize() -> void:
	var root3 := Node3D.new()
	root3.name = "Bioma"
	var nodes := []
	var ground := MeshInstance3D.new()
	ground.mesh = BoxMesh.new()
	ground.mesh.size = Vector3(24,.2,15)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color("87af56")
	ground.material_override = mat
	ground.position.y = -.1
	nodes.append(ground)
	var cam := Camera3D.new()
	cam.position = Vector3(0,4,13)
	cam.rotation.x = -.18
	cam.fov = 42.
	nodes.append(cam)
	var tree = load("res://addons/godot_flora/tree.gd").new()
	tree.position = Vector3(-4,0,-1)
	tree.fields = {"trunk.height":4.2}
	nodes.append(tree)
	var rock := Rock3D.new()
	rock.position = Vector3(3,0,-1)
	nodes.append(rock)
	var grass := GrassField3D.new()
	grass.position.z = 1.
	nodes.append(grass)
	var weather := Elements3D.new()
	weather.start_hour = 8.
	nodes.append(weather)
	var fence := Fence3D.new()
	fence.follow = "points"
	fence.curve = Curve3D.new()
	fence.curve.add_point(Vector3(-3,0,0))
	fence.curve.add_point(Vector3(3,0,0))
	fence.position = Vector3(0,0,-2.6)
	nodes.append(fence)
	var water := ShallowWater3D.new()
	water.position = Vector3(1,-.12,1)
	var bed := PackedFloat32Array()
	var values := PackedVector3Array()
	for i in 81:
		bed.append(.013*(i%9))
		values.append(Vector3(.32 if i%9 < 4 else .18,.3,-.12))
	water.set_meta("c3d_bed",bed)
	water.set_meta("c3d_water_state",values)
	nodes.append(water)
	var site = load("res://addons/godot_fauna/site.gd").new()
	site.kind = "Range"
	site.species = "rabbit"
	site.count = 2
	site.half_size = Vector2(1.3,1.)
	site.position = Vector3(-2,.18,3)
	var mesh := SphereMesh.new()
	mesh.radial_segments = 6
	mesh.rings = 3
	mesh.height = .36
	mesh.radius = .25
	site.set_meta("c3d_mesh",mesh)
	site.set_meta("c3d_brain","res://rabbit.noetic.ron")
	site.set_meta("c3d_needs",{"Hunger":100.,"Fatigue":0.})
	nodes.append(site)
	var food = load("res://addons/godot_fauna/site.gd").new()
	food.kind = "Food"
	food.position = Vector3(-1.,0.,2.1)
	food.radius = .15
	nodes.append(food)
	var rig = load("res://addons/godot_puppet/test_rig.gd").make()
	rig.name = "Rig"
	var skin := MeshInstance3D.new()
	skin.mesh = CapsuleMesh.new()
	skin.mesh.radius = .24
	skin.mesh.height = 1.7
	skin.mesh.radial_segments = 8
	skin.mesh.rings = 3
	skin.position.y = .85
	rig.add_child(skin,true)
	rig.add_child(Puppet3D.new(),true)
	nodes.append(rig)
	for node in nodes:
		root3.add_child(node, true)
		node.owner = root3
		for child in node.get_children():
			child.owner = root3
	var scene := PackedScene.new()
	var err := scene.pack(root3)
	if err == OK:
		err = ResourceSaver.save(scene, "res://bioma.tscn")
	root3.free()
	if err == OK and not OS.get_cmdline_user_args().is_empty():
		var saved := (load("res://bioma.tscn") as PackedScene).instantiate()
		var exporter = load("res://addons/c3d/exporter.gd").new()
		assert(exporter._has_addons(saved))
		var mixed := RigidBody3D.new()
		assert(not exporter._has_addons(mixed))
		mixed.set_meta("c3d_dialogue", "conversa")
		assert(exporter._has_addons(mixed) and exporter.deployment_name(mixed).begins_with("N"))
		mixed.free()
		var data: Dictionary = exporter.extract(saved)
		saved.free()
		if not exporter.errors.is_empty():
			printerr(exporter.errors)
			quit(1)
			return
		# Compare against the extension after serialization, including the
		# sloping floor, initial current, and reflective boundary conditions.
		var grid := ShallowGrid.new()
		var h := PackedFloat32Array()
		for v in values:
			h.append(v.x)
		if not grid.configure(9,4./9.,bed,h) or not grid.set_reservoir(values) or not grid.set_reservoir(PackedVector3Array()):
			quit(1)
			return
		var ref := FileAccess.open(OS.get_cmdline_user_args()[0]+".water",FileAccess.WRITE)
		for tick in 330:
			grid.step(1./30.)
			for i in 81:
				var q := grid.sample(i%9,floori(i/9.))
				ref.store_float(q.x)
				ref.store_float(q.y)
				ref.store_float(q.z)
		ref.close()
		var file := FileAccess.open(OS.get_cmdline_user_args()[0],FileAccess.WRITE)
		file.store_string(JSON.stringify(data,"",true,true))
		file.close()
		if FileAccess.file_exists("res://data/flora.json"):
			var forest := FloraForest3D.new()
			forest.name = "Vale"
			forest.set_meta("c3d_center",Vector3(15,38.71,13))
			var check = load("res://addons/c3d/exporter.gd").new()
			var trees: Array = check.extract(forest).objects
			forest.free()
			if not check.errors.is_empty() or trees.size() != 12 or trees[0].procedure.far or not trees[-1].procedure.far:
				quit(1)
				return
	quit(err)
