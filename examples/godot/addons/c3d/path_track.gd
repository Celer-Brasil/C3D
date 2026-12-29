@tool
extends RefCounted
## Amostra PathFollow3D fora da arvore, sem executar scripts nem iniciar o player.


static func validate(guide: PathFollow3D, clip: Animation, track: int) -> String:
	var path := guide.get_parent() as Path3D
	if not path or not path.curve or path.curve.point_count < 2:
		return "PathFollow3D requer Path3D com Curve3D de pelo menos dois pontos."
	var length := path.curve.get_baked_length()
	if not is_finite(length) or length <= 0.0:
		return "Curve3D sem comprimento valido."
	if guide.top_level or guide.rotation_mode != PathFollow3D.ROTATION_NONE or guide.h_offset or guide.v_offset:
		return "PathFollow3D requer Rotation Mode None, sem offsets nem Top Level."
	var field := str(clip.track_get_path(track).get_concatenated_subnames())
	if clip.track_get_type(track) != Animation.TYPE_VALUE or field not in ["progress", "progress_ratio"] \
			or clip.value_track_get_update_mode(track) != Animation.UPDATE_CONTINUOUS \
			or clip.track_get_interpolation_type(track) != Animation.INTERPOLATION_LINEAR:
		return "Anime progress ou progress_ratio com interpolacao linear continua."
	var count := clip.track_get_key_count(track)
	if count < 2 or not is_zero_approx(clip.track_get_key_time(track,0)) \
			or not is_equal_approx(clip.track_get_key_time(track,count-1),clip.length):
		return "Coloque chaves no inicio e no fim do clipe."
	var limit := 1.0 if field == "progress_ratio" else length
	for i in count:
		var value = clip.track_get_key_value(track,i)
		if typeof(value) not in [TYPE_FLOAT,TYPE_INT] or not is_finite(value) or value < 0 or value > limit:
			return "Progresso fora dos limites da curva."
	if clip.loop_mode == Animation.LOOP_LINEAR and not position_at(guide,clip,track,0).is_equal_approx(position_at(guide,clip,track,clip.length)):
		return "Feche o percurso ou use Loop Ping-Pong."
	return ""


static func position_at(guide: PathFollow3D, clip: Animation, track: int, time: float) -> Vector3:
	var curve: Curve3D = guide.get_parent().curve
	var distance: float = clip.value_track_interpolate(track,time)
	if clip.track_get_path(track).get_concatenated_subnames() == &"progress_ratio":
		distance *= curve.get_baked_length()
	return curve.sample_baked(distance,guide.cubic_interp)
