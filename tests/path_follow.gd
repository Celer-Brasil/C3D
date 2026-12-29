extends SceneTree
## Confronta o bake fora da arvore com o player real depois de reabrir a cena.
const Exporter = preload("res://addons/c3d/exporter.gd")
const Motion = preload("res://addons/c3d/animation.gd")


func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var path := Path3D.new()
	path.name = "Trilho"
	path.position = Vector3(2,1,-3)
	path.rotation.y = 0.65
	path.curve = Curve3D.new()
	path.curve.add_point(Vector3.ZERO,Vector3.ZERO,Vector3(2,1,0))
	path.curve.add_point(Vector3(2,2,-3),Vector3(-1,0,2))
	var guide := PathFollow3D.new()
	guide.name = "Guia"
	guide.rotation_mode = PathFollow3D.ROTATION_NONE
	path.add_child(guide)
	guide.owner = path
	var mesh := MeshInstance3D.new()
	mesh.name = "Carga"
	mesh.mesh = BoxMesh.new()
	mesh.position = Vector3(0,0.25,1)
	guide.add_child(mesh)
	mesh.owner = path
	var clip := Animation.new()
	clip.loop_mode = Animation.LOOP_PINGPONG
	clip.add_track(Animation.TYPE_VALUE)
	clip.track_set_path(0,"Guia:progress_ratio")
	clip.track_insert_key(0,0,0.0)
	clip.track_insert_key(0,0.4,0.25)
	clip.track_insert_key(0,1,1.0)
	var library := AnimationLibrary.new()
	library.add_animation("ir",clip)
	var player := AnimationPlayer.new()
	player.name = "Player"
	player.add_animation_library("",library)
	player.autoplay = "ir"
	path.add_child(player)
	player.owner = path
	var camera := Camera3D.new()
	camera.position = Vector3(1,1,7)
	camera.current = true
	path.add_child(camera)
	camera.owner = path
	var packed := PackedScene.new()
	assert(packed.pack(path) == OK)
	if OS.get_cmdline_user_args().has("--fixture"):
		assert(ResourceSaver.save(packed,"res://trilho.tscn") == OK)
	path.free()
	for ratio in [true,false]:
		path = packed.instantiate()
		player = path.get_node("Player")
		guide = path.get_node("Guia")
		mesh = guide.get_node("Carga")
		if not ratio:
			guide.cubic_interp = false
			clip.track_set_path(0,"Guia:progress")
			clip.track_set_key_value(0,2,path.curve.get_baked_length())
		var exporter := Exporter.new()
		var data := exporter.extract(path)
		assert(exporter.errors.is_empty(),str(exporter.errors))
		var motion: Dictionary = data.objects[0].clip
		assert(motion.pingpong and motion.samples.size()==31)
		var origin := path.transform * guide.transform * mesh.position
		root.add_child(path)
		player.play("ir")
		for i in 31:
			player.seek(i/30.0,true)
			var row: Array = motion.samples[i]
			var expected := Motion.AXES * (mesh.global_position-origin)
			assert(expected.distance_to(Vector3(row[0],row[1],row[2]))<0.0001,str(i))
		root.remove_child(path)
		guide.rotation_mode = PathFollow3D.ROTATION_Y
		exporter = Exporter.new()
		exporter.extract(path)
		assert(not exporter.errors.is_empty())
		guide.rotation_mode = PathFollow3D.ROTATION_NONE
		path.curve = Curve3D.new()
		exporter = Exporter.new()
		exporter.extract(path)
		assert(not exporter.errors.is_empty())
		path.free()
	print("OK: PathFollow3D, progress e progress_ratio, 62 poses")
	quit()
