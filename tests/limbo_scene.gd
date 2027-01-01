extends SceneTree
## Detached real combat actors, plus a controllable stand-in for Game.hero.
func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var args := OS.get_cmdline_user_args()
	var exporter = load(args[0]+"/examples/godot/addons/c3d/exporter.gd").new()
	var scene := Node3D.new()
	scene.name = "Arena"
	scene.set_meta("c3d_exclude_autoloads",["Game","VaelDebug"])
	var cam := Camera3D.new()
	cam.position = Vector3(0,7.5,9)
	cam.rotation.x = -.68
	cam.fov = 38.
	scene.add_child(cam)
	var light := DirectionalLight3D.new()
	light.rotation = Vector3(-1.,-.7,0)
	scene.add_child(light)
	var ground := MeshInstance3D.new()
	ground.name = "Ground"
	ground.mesh = BoxMesh.new()
	ground.mesh.size = Vector3(26,.2,22)
	ground.position.y = -.1
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color("253034")
	ground.material_override = mat
	scene.add_child(ground)
	var actors = load(args[0]+"/tests/vael_actors.gd")
	actors.hero(scene, Vector3(0,0,.4 if args.size()==3 else 1.6), 550)
	# Dark stone dais with four collision rails and a brass training circle.
	var rim := StaticBody3D.new()
	rim.name = "Rim"
	scene.add_child(rim)
	for sign_x in [-1,1]:
		for axis in [Vector3.RIGHT, Vector3.BACK]:
			var wall := CollisionShape3D.new()
			wall.shape = BoxShape3D.new()
			wall.shape.size = Vector3(.22,1.,7.4) if axis.x else Vector3(10.,1.,.22)
			wall.position = sign_x * axis * (5.1 if axis.x else 3.7)
			rim.add_child(wall)
			var block := BoxMesh.new()
			block.size = wall.shape.size
			prop(scene,block,wall.position+Vector3.DOWN*.23,"535a59")
	for x in [-4.85,4.85]:
		for z in [-3.4,3.4]:
			var pillar := BoxMesh.new()
			pillar.size = Vector3(.68,1.15,.68)
			prop(scene,pillar,Vector3(x,.575,z),"334349")
			var cap := BoxMesh.new()
			cap.size = Vector3(.78,.1,.78)
			prop(scene,cap,Vector3(x,1.18,z),"b28c56")
	for radius in [2.72,2.87]:
		# The lines are flat inlays. Just two triangles per segment.
		var ring := SurfaceTool.new()
		ring.begin(Mesh.PRIMITIVE_TRIANGLES)
		for j in 48:
			var a := Vector3.RIGHT.rotated(Vector3.UP,TAU*j/48.)
			var b := Vector3.RIGHT.rotated(Vector3.UP,TAU*(j+1)/48.)
			for vertex in [a*(radius-.018),b*(radius+.018),a*(radius+.018),
					a*(radius-.018),b*(radius-.018),b*(radius+.018)]:
				ring.set_normal(Vector3.UP)
				ring.add_vertex(vertex)
		ring.index()
		prop(scene,ring.commit(),Vector3.UP*.015,"bf935d")
	var kinds := args.slice(2)
	if kinds.is_empty():
		kinds = PackedStringArray(["goblin","goblin-brute"])
	for i in kinds.size():
		var solo := kinds.size()==1
		var at := Vector3(-3.1,0,-1.4) if solo else Vector3(-2+4*(i%2),0,-1.0-i*0.45)
		actors.enemy(scene, i, kinds[i], at, 530, solo)
	var data: Dictionary = exporter.extract(scene)
	if not exporter.errors.is_empty():
		printerr(exporter.errors)
	var f := FileAccess.open(args[1]+"/arena.json",FileAccess.WRITE)
	f.store_string(JSON.stringify(data,"",true,true))
	f.close()
	scene.free()
	quit(int(not exporter.errors.is_empty()))


func prop(scene: Node3D, mesh: Mesh, at: Vector3, tint: String) -> void:
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.position = at
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(tint)
	instance.material_override = mat
	scene.add_child(instance)
