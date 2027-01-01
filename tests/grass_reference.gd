extends SceneTree
## Use the actual GrassField3D and its RGBA8 tracks image as the reference.
func _initialize() -> void:
	var scene := Node3D.new()
	scene.name = "Footprints"
	var field := GrassField3D.new()
	field.wind = Vector2.ZERO
	field.recovery = 1.1
	field.position = Vector3(-.75,0,1.25)
	scene.add_child(field)
	var cam := Camera3D.new()
	cam.position = Vector3(0,4,12)
	scene.add_child(cam)
	for i in 2:
		var foot := MeshInstance3D.new()
		foot.name = "Step%d" % i
		foot.mesh = BoxMesh.new()
		foot.add_to_group(&"grass_tramplers")
		foot.set_meta("grass_radius", .55 if i == 0 else .33)
		foot.set_meta("grass_strength", .94 if i == 0 else .67)
		scene.add_child(foot)
	var exporter = load("res://addons/c3d/exporter.gd").new()
	var data: Dictionary = exporter.extract(scene)
	if not exporter.errors.is_empty():
		printerr(exporter.errors)
		quit(1)
		return
	var path := OS.get_cmdline_user_args()[0]
	var file := FileAccess.open(path + ".json", FileAccess.WRITE)
	file.store_string(JSON.stringify(data,"",true,true))
	file.close()
	var roots := PackedVector2Array()
	for obj in data.objects:
		if obj.get("addon") != "grass":
			continue
		for surface in obj.surfaces:
			var v: Array = surface.points
			for i in range(0, v.size(), 3):
				var x := -(roundi(v[i][1]*2048)+roundi(v[i+1][1]*2048))/4096.
				var z := -(roundi(v[i][0]*2048)+roundi(v[i+1][0]*2048))/4096.
				roots.append(Vector2(x-obj.at[1], z-obj.at[0]))
	var tracks = field.tracks
	var out := FileAccess.open(path + ".bin", FileAccess.WRITE)
	out.store_32(roots.size())
	var origin := roots[0]
	for tick in 150:
		var movement := Vector2((tick%36-18)*.06, .07*sin(tick*.2))
		if tick>=36 and tick<72:
			movement.x += 4. # Teleport without a connecting stripe.
		for actor in 2:
			var at := origin + movement * (1 if actor == 0 else -1)
			var active := tick < 102 and (actor == 0 or tick<21 or tick>=78)
			if active:
				tracks.follow(actor,at,.55 if actor == 0 else .33,.94 if actor == 0 else .67)
			out.store_float(at.x)
			out.store_float(at.y)
			out.store_float(1. if active else 0.)
		tracks.update(origin,1./30.,field.recovery)
		for p in roots:
			var uv: Vector2 = p/tracks.STEP - Vector2(tracks.origin) - Vector2(.5,.5)
			var a := Vector2i(uv.floor())
			var f := uv - Vector2(a)
			var sample := Color(0,0,0,0)
			for j in 4:
				var weight := (f.x if j&1 else 1.-f.x)*(f.y if j&2 else 1.-f.y)
				sample += tracks.image.get_pixel(a.x+(j&1),a.y+(j>>1))*weight
			out.store_float((sample.r*255.-128.)/127.)
			out.store_float((sample.g*255.-128.)/127.)
			out.store_float(sample.b)
	out.close()
	scene.free()
	quit()
