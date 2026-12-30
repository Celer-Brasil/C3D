@tool
extends RefCounted

# A C3D armazena uma articulacao por vertice. Os eixos de repouso sao
# incorporados aos vertices e aos deslocamentos, preservando o pivo do ator.
const AXES := Basis(Vector3(0, -1, 0), Vector3(0, 0, 1), Vector3(-1, 0, 0))
var rig: Skeleton3D
var skin: Skin
var bases: Array[Basis] = []
var bones: Array[Dictionary] = []
var mapping: Array[int] = []
var to_rest: Array[Transform3D] = []
var axes: Basis
var mixed := 0
var source_ids: Array[int] = []


func prepare(mesh: MeshInstance3D, world: Transform3D) -> String:
	rig = mesh.get_node_or_null(mesh.skeleton) as Skeleton3D
	if not rig or mesh.get_parent() != rig or mesh.top_level or not mesh.transform.is_equal_approx(Transform3D.IDENTITY):
		return "centralize a malha sob o Skeleton3D indicado por skeleton."
	var count := rig.get_bone_count()
	skin = mesh.skin if mesh.skin else rig.create_skin_from_rest_transforms()
	var used := {}
	var prune := OS.get_cmdline_user_args().has("--native-app")
	if prune:
		# Retain all positively weighted joints and their ancestors. Blender
		# controllers without vertex weights need no space in the palette.
		for k in mesh.mesh.get_surface_count():
			var arrays := mesh.mesh.surface_get_arrays(k)
			var ids = arrays[Mesh.ARRAY_BONES]
			var weights = arrays[Mesh.ARRAY_WEIGHTS]
			if ids == null or weights == null or ids.size() != weights.size():
				return "pesos de Skin inconsistentes."
			for j in ids.size():
				if weights[j] <= 0:
					continue
				var bind: int = ids[j]
				if bind < 0 or bind >= skin.get_bind_count():
					return "indice fora da Skin."
				var label := skin.get_bind_name(bind)
				var i := rig.find_bone(label) if label != &"" else skin.get_bind_bone(bind)
				if i < 0 or i >= count:
					return "vinculo de Skin sem osso correspondente."
				while i >= 0 and not used.has(i):
					used[i] = true
					i = rig.get_bone_parent(i)
	for i in count:
		if not prune or used.has(i):
			source_ids.append(i)
	if source_ids.is_empty() or source_ids.size() > 24:
		return "use de 1 a 24 ossos por esqueleto apos remover controles sem peso."
	axes = AXES * world.basis
	var scale := axes.get_scale()
	if not scale.is_equal_approx(Vector3.ONE * scale.x) or axes.determinant() <= 0:
		return "use escala uniforme positiva no esqueleto."
	for i in source_ids:
		var parent := rig.get_bone_parent(i)
		if parent >= i or (not bones.is_empty() and parent < 0) or not rig.is_bone_enabled(i):
			return "use uma raiz, ossos ativos e pais antes dos filhos."
		var rest := rig.get_bone_global_rest(i)
		var rigid := rest.basis.orthonormalized()
		if (not rest.basis.is_equal_approx(rigid) and (not prune or (rest.basis.x - rigid.x).length() > 0.0001 or (rest.basis.y - rigid.y).length() > 0.0001 or (rest.basis.z - rigid.z).length() > 0.0001)) or rest.basis.determinant() < 0:
			return "remova a escala do repouso dos ossos."
		var pivot := axes * rest.origin
		var offset := pivot
		if parent >= 0:
			offset -= axes * rig.get_bone_global_rest(parent).origin
		bases.append(axes * rest.basis)
		bones.append({"name": str(rig.get_bone_name(i)), "parent": source_ids.find(parent),
			"offset": [offset.x, offset.y, offset.z], "pivot": [pivot.x, pivot.y, pivot.z]})
	for i in skin.get_bind_count():
		var label := skin.get_bind_name(i)
		var bone := rig.find_bone(label) if label != &"" else skin.get_bind_bone(i)
		if bone < 0 or bone >= count:
			return "vinculo de Skin sem osso correspondente."
		mapping.append(source_ids.find(bone))
		to_rest.append(rig.get_bone_global_rest(bone) * skin.get_bind_pose(i))
	return ""


func bind_vertices(surface: Dictionary, arrays: Array) -> String:
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var ids: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
	var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
	if verts.is_empty() or ids.size() != weights.size() or ids.size() not in [verts.size()*4, verts.size()*8]:
		return "use quatro ou oito pesos por vertice."
	var stride := 8 if ids.size() == verts.size()*8 else 4
	var joints := PackedInt32Array()
	for i in verts.size():
		var best := -1
		for j in range(i*stride, (i+1)*stride):
			if weights[j] <= 0:
				continue
			if ids[j] < 0 or ids[j] >= mapping.size():
				return "indice fora da Skin."
			if best == -1 or weights[j] > weights[best]:
				best = j
		if best == -1:
			return "vertice sem peso positivo."
		if weights[best] < 0.9999:
			mixed += 1
		var slot := ids[best]
		var point := axes * (to_rest[slot] * verts[i])
		surface.points.append([point.x, point.y, point.z])
		joints.append(mapping[slot])
	surface.joints = joints
	return ""


func bake(track: Dictionary, errors: PackedStringArray, path: String) -> Dictionary:
	var clip: Animation = track.get("clip")
	var loop := clip != null and clip.loop_mode == Animation.LOOP_LINEAR
	var fps := 30
	var count := maxi(2, roundi(clip.length * fps)) if clip else 1
	var samples: Array[Array] = []
	for frame in range(count + int(not loop)):
		var t := (clip.length * frame / count) if clip else 0.0
		var row: Array = [0.0, 0.0, 0.0]
		for i in bones.size():
			var rest := rig.get_bone_rest(i)
			var pos := rig.get_bone_pose_position(i)
			var rot := rig.get_bone_pose_rotation(i)
			var size := rig.get_bone_pose_scale(i)
			if clip:
				if track.position.has(i):
					pos = clip.position_track_interpolate(track.position[i], t)
				if track.rotation.has(i):
					rot = clip.rotation_track_interpolate(track.rotation[i], t)
				if track.scale.has(i):
					size = clip.scale_track_interpolate(track.scale[i], t)
			if not size.is_equal_approx(Vector3.ONE) or (i != 0 and not pos.is_equal_approx(rest.origin)):
				errors.append(path + ": use rotacoes e desloque apenas a raiz (" + str(rig.get_bone_name(i)) + ").")
				return {}
			if i == 0:
				var shift := axes * (pos - rest.origin)
				row = [shift.x, shift.y, shift.z]
			var parent := rig.get_bone_parent(i)
			var base := axes if parent < 0 else bases[parent]
			var diff := base * Basis(rot.normalized()) * bases[i].inverse()
			var turn := diff.orthonormalized().get_euler(EULER_ORDER_ZYX) * (180.0 / PI)
			row.append_array([turn.x, turn.y, turn.z])
		samples.append(row)
	return {"samples": samples, "fps": fps, "loop": loop,
		"pingpong": clip != null and clip.loop_mode == Animation.LOOP_PINGPONG,
		"speed": track.player.speed_scale * count / (fps * clip.length) if clip else 1.0}
