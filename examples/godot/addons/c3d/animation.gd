@tool
extends RefCounted

# Amostrar sem chamar play/seek: nao modificar a cena nem executar trilhas de metodos.
const PathTrack = preload("path_track.gd")
const FPS := 30
const AXES := Basis(Vector3(0, -1, 0), Vector3(0, 0, 1), Vector3(-1, 0, 0))
var tracks: Dictionary = {}
var skeletons: Dictionary = {}
var errors: PackedStringArray = []


func collect(player: AnimationPlayer) -> void:
	if not player.active or player.autoplay.is_empty():
		return
	var root := player.get_node_or_null(player.root_node)
	var clip := player.get_animation(player.autoplay)
	if not root or not clip or player.speed_scale <= 0 or clip.length > 60 or clip.length <= 0:
		errors.append(str(player.name) + ": confira a raiz, o autoplay, a velocidade e a duracao (ate 60 s).")
		return
	for i in clip.get_track_count():
		if not clip.track_is_enabled(i) or not clip.track_get_key_count(i):
			continue
		var path := clip.track_get_path(i)
		var target := root.get_node_or_null(NodePath(path.get_concatenated_names()))
		var kind := clip.track_get_type(i)
		var property := str(path.get_concatenated_subnames())
		if target is PathFollow3D:
			var issue := PathTrack.validate(target,clip,i)
			if issue or tracks.has(target):
				errors.append(str(path) + ": " + (issue if issue else "Use uma trilha por PathFollow3D."))
			else:
				tracks[target] = {"player": player, "clip": clip, "indices": [i]}
			continue
		if target is Skeleton3D and not property.is_empty():
			var bone: int = target.find_bone(property)
			var channel := {Animation.TYPE_POSITION_3D: "position", Animation.TYPE_ROTATION_3D: "rotation",
				Animation.TYPE_SCALE_3D: "scale"}.get(kind, "") as String
			if bone < 0 or channel.is_empty():
				errors.append(str(path) + ": trilha ou osso invalido.")
				continue
			if not skeletons.has(target):
				skeletons[target] = {"player": player, "clip": clip, "position": {}, "rotation": {}, "scale": {}}
			var data: Dictionary = skeletons[target]
			if data.player != player or data[channel].has(bone):
				errors.append(str(path) + ": trilhas de osso conflitantes.")
				continue
			data[channel][bone] = i
			continue
		if target is CollisionObject3D or target is CollisionShape3D or target is Camera3D or target is Light3D:
			errors.append(str(path) + ": o autoplay move apenas malhas e grupos visuais.")
			continue
		if not target is Node3D or (kind == Animation.TYPE_VALUE and property not in ["position", "rotation", "rotation_degrees"]) \
				or kind not in [Animation.TYPE_POSITION_3D, Animation.TYPE_ROTATION_3D, Animation.TYPE_VALUE] \
				or (kind != Animation.TYPE_VALUE and not property.is_empty()):
			errors.append(str(path) + ": suporte a posicao e rotacao rigidas no autoplay.")
			continue
		if not tracks.has(target):
			tracks[target] = {"player": player, "clip": clip, "indices": []}
		if tracks[target].player != player:
			errors.append(str(path) + ": mais de um autoplay no mesmo no.")
			continue
		tracks[target].indices.append(i)


func _local(node: Node3D, time: float) -> Transform3D:
	var result := node.transform
	if not tracks.has(node):
		return result
	var clip: Animation = tracks[node].clip
	if node is PathFollow3D:
		result.origin = PathTrack.position_at(node,clip,tracks[node].indices[0],time)
		return result
	for i: int in tracks[node].indices:
		match clip.track_get_type(i):
			Animation.TYPE_POSITION_3D:
				result.origin = clip.position_track_interpolate(i, time)
			Animation.TYPE_ROTATION_3D:
				result.basis = Basis(clip.rotation_track_interpolate(i, time)) * Basis.from_scale(node.scale)
			Animation.TYPE_VALUE:
				var value: Vector3 = clip.value_track_interpolate(i, time)
				var property := str(clip.track_get_path(i).get_concatenated_subnames())
				if property == "position":
					result.origin = value
				else:
					if property == "rotation_degrees":
						value *= PI / 180.0
					result.basis = Basis.from_euler(value, node.rotation_order) * Basis.from_scale(node.scale)
	return result


func bake(mesh: MeshInstance3D, world: Transform3D) -> Dictionary:
	var chain: Array[Node3D] = []
	var node: Node = mesh
	var player: AnimationPlayer
	while node is Node3D:
		chain.push_front(node)
		if tracks.has(node):
			if player and player != tracks[node].player:
				errors.append(str(mesh.name) + ": dois players na mesma cadeia.")
				return {}
			player = tracks[node].player
		if node.top_level:
			break
		node = node.get_parent()
	if not player:
		return {}
	var clip := player.get_animation(player.autoplay)
	var loop := clip.loop_mode == Animation.LOOP_LINEAR
	var count := maxi(2, roundi(clip.length * FPS))
	var samples: Array[Array] = []
	for i in range(count + int(not loop)):
		var pose := Transform3D.IDENTITY
		for part in chain:
			pose *= _local(part, clip.length * i / count)
		# A pose original ja esta nos vertices. Exportar so a diferenca.
		var diff := pose.basis * world.basis.inverse()
		if not (diff.transposed() * diff).is_equal_approx(Basis.IDENTITY) or diff.determinant() < 0:
			errors.append(str(mesh.name) + ": deformacao nao rigida na animacao.")
			return {}
		var turn := (AXES * diff * AXES.transposed()).get_euler(EULER_ORDER_ZYX) * (180.0 / PI)
		var offset := AXES * (pose.origin - world.origin)
		samples.append([offset.x, offset.y, offset.z, turn.x, turn.y, turn.z])
	return {"samples": samples, "fps": FPS, "loop": loop, "pingpong": clip.loop_mode == Animation.LOOP_PINGPONG,
		"speed": player.speed_scale * count / (FPS * clip.length)}
