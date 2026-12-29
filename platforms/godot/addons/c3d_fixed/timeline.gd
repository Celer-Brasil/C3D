@tool
extends RefCounted
## Marcadores nativos do AnimationPlayer. Tempos em ms e ancoras no plano XY da C3D.

static func fps(clip: Animation) -> int:
	return clampi(roundi(1.0 / maxf(clip.step, 0.001)), 1, 60)


static func frames(clip: Animation) -> int:
	return maxi(2, roundi(clip.length * fps(clip)) + int(clip.loop_mode == Animation.LOOP_NONE))


## Amostra a cadeia do osso sem tocar o clipe, mover o ator ou depender da arvore ativa.
static func anchor(rig: Skeleton3D, clip: Animation, bone: int, time: float) -> Array:
	var point := Vector3.ZERO
	while bone >= 0:
		var path := NodePath(str(rig.name) + ":" + rig.get_bone_name(bone))
		var local := rig.get_bone_rest(bone)
		var pos := clip.find_track(path, Animation.TYPE_POSITION_3D)
		var rot := clip.find_track(path, Animation.TYPE_ROTATION_3D)
		if pos >= 0 and clip.track_is_enabled(pos) and clip.track_get_key_count(pos):
			local.origin = clip.position_track_interpolate(pos, time)
		if rot >= 0 and clip.track_is_enabled(rot) and clip.track_get_key_count(rot):
			local.basis = Basis(clip.rotation_track_interpolate(rot, time))
		point = local * point
		bone = rig.get_bone_parent(bone)
	return [snappedf(point.x, 0.001), snappedf(-point.z, 0.001)]


static func read(actor: Node3D, errors: PackedStringArray) -> Dictionary:
	var player := actor.get_node("AnimationPlayer") as AnimationPlayer
	var rig := actor.get_node("Esqueleto") as Skeleton3D
	var result := {}
	for key in player.get_animation_list():
		if key == &"RESET":
			continue
		var clip := player.get_animation(key)
		var label := str(actor.name) + "/" + str(key)
		var loop := clip.loop_mode == Animation.LOOP_LINEAR
		if clip.loop_mode == Animation.LOOP_PINGPONG:
			errors.append(label + ": use repeticao linear ou clipe unico")
		var names := clip.get_marker_names()
		if names.is_empty():
			continue
		var length := float(frames(clip) - int(not loop)) / fps(clip)
		if absf(length - clip.length) > 0.0005:
			errors.append(label + ": alinhe a duracao aos quadros da C3D (%d fps)" % fps(clip))
		var times := {}
		var anchors := {}
		for mark in names:
			var time := clip.get_marker_time(mark)
			var ms := roundi(time * 1000.0)
			if time < 0 or time > clip.length or (loop and ms >= roundi(length * 1000.0)):
				errors.append(label + ": marcador fora do clipe " + str(mark))
			times[str(mark)] = ms
			var bone := rig.find_bone(mark)
			if bone >= 0:
				anchors[str(mark)] = anchor(rig, clip, bone, time)
		result[str(key)] = {"duration": length * 1000.0, "loop": loop, "times": times, "anchors": anchors}
	return result
