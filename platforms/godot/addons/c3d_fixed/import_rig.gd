extends SceneTree
## Importa malhas rigidas por osso da C3D como Skeleton3D e clipes editaveis.

func axis(p: Array) -> Vector3:
	return Vector3(p[0], p[2], -p[1])


func build(id: String, data: Dictionary) -> void:
	var root := Node3D.new()
	root.name = id.capitalize()
	var rig := Skeleton3D.new()
	rig.name = "Esqueleto"
	root.add_child(rig)
	rig.owner = root
	var origins: Array[Vector3] = []
	for i in data.bones.size():
		var bone: Array = data.bones[i]
		var parent := int(bone[0])
		var rest := axis(bone.slice(1))
		rig.add_bone(data.names[i])
		rig.set_bone_parent(i, parent)
		rig.set_bone_rest(i, Transform3D(Basis.IDENTITY, rest))
		rig.set_bone_pose_position(i, rest)
		origins.append(rest if parent < 0 else origins[parent] + rest)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for face in data.faces:
		var color := Color(sqrt(face[3][0] / 255.0), sqrt(face[3][1] / 255.0), sqrt(face[3][2] / 255.0))
		for k in [0, 2, 1]:
			var v: Array = data.vertices[int(face[k])]
			var b := int(v[2])
			st.set_bones(PackedInt32Array([b, 0, 0, 0]))
			st.set_weights(PackedFloat32Array([1, 0, 0, 0]))
			st.set_color(color)
			st.set_normal(axis(v[1]))
			st.add_vertex(origins[b] + axis(v[0]))
	st.index()
	var body := MeshInstance3D.new()
	body.name = "Modelo"
	var glow := PackedInt32Array()
	var both := PackedInt32Array()
	for i in data.faces.size():
		if int(data.faces[i][4]) & 1:
			glow.append(i)
		if int(data.faces[i][4]) & 2:
			both.append(i)
	body.set_meta("dupla_face", both)
	body.set_meta("faces_emissivas", glow)
	body.mesh = st.commit()
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.roughness = 0.85
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	body.material_override = mat
	rig.add_child(body)
	body.skeleton = NodePath("..")
	body.skin = rig.create_skin_from_rest_transforms()
	body.owner = root
	var player := AnimationPlayer.new()
	player.name = "AnimationPlayer"
	root.add_child(player)
	player.owner = root
	var library := AnimationLibrary.new()
	for def in data.clips:
		var clip := Animation.new()
		var fps := float(def[1])
		var loop: bool = def[2]
		var rows: Array = def[3]
		clip.length = (rows.size() if loop else rows.size() - 1) / fps
		clip.step = 1.0 / fps
		clip.loop_mode = Animation.LOOP_LINEAR if loop else Animation.LOOP_NONE
		var pos := clip.add_track(Animation.TYPE_POSITION_3D)
		clip.track_set_path(pos, NodePath("Esqueleto:" + data.names[0]))
		for i in data.bones.size():
			var track := clip.add_track(Animation.TYPE_ROTATION_3D)
			clip.track_set_path(track, NodePath("Esqueleto:" + data.names[i]))
			for f in rows.size():
				var row: Array = rows[f]
				if i == 0:
					clip.position_track_insert_key(pos, f / fps, origins[0] + axis(row) / 2048.0)
				var j: int = 3 + 3 * i
				var a := axis(row.slice(j, j + 3)) * (TAU / 65536.0)
				var rot := Basis(Vector3.UP, a.y) * Basis(Vector3.BACK, a.z) * Basis(Vector3.RIGHT, a.x)
				clip.rotation_track_insert_key(track, f / fps, rot.get_rotation_quaternion())
		library.add_animation(def[0], clip)
	player.add_animation_library("", library)
	var scene := PackedScene.new()
	assert(scene.pack(root) == OK)
	assert(ResourceSaver.save(scene, "res://atores/" + id + ".tscn") == OK)
	print(id, " ossos=", origins.size(), " clipes=", library.get_animation_list().size())
	root.free()


func _initialize() -> void:
	var source: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	for id in source:
		build(id, source[id])
	quit()
