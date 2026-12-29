extends AnimationTree
## Maquina plana. Cada estado toca o clipe de mesmo nome. O controlador
## escolhe o destino sem passar por estados intermediarios de combate.
var player: AnimationNodeStateMachinePlayback
var fades := {}
var current_animation: StringName
var current_animation_position: float:
	get:
		return player.get_current_play_position() if player else 0.0
var current_animation_length: float:
	get:
		return get_animation(current_animation).length


func transitions(errors: PackedStringArray) -> Dictionary:
	var graph := tree_root as AnimationNodeStateMachine
	var source := get_node_or_null(anim_player) as AnimationPlayer
	var result := {}
	if not graph or not source:
		errors.append(str(name) + ": use uma maquina de estados ligada ao AnimationPlayer")
		return result
	for key in source.get_animation_list():
		var node := graph.get_node(key) as AnimationNodeAnimation if graph.has_node(key) else null
		if not node or node.animation != key:
			errors.append(str(key) + ": use um estado de mesmo nome para o clipe")
		result[key] = {}
	for i in graph.get_transition_count():
		var a := graph.get_transition_from(i)
		var b := graph.get_transition_to(i)
		var edge := graph.get_transition(i)
		if edge.advance_mode == AnimationNodeStateMachineTransition.ADVANCE_MODE_DISABLED:
			continue
		if not result.has(a) or not result.has(b) or a == b or edge.xfade_curve or not edge.reset \
				or edge.switch_mode != AnimationNodeStateMachineTransition.SWITCH_MODE_IMMEDIATE \
				or edge.advance_mode != AnimationNodeStateMachineTransition.ADVANCE_MODE_ENABLED:
			errors.append(str(a) + " -> " + str(b) + ": use transicao direta, imediata, linear e com reset")
			continue
		result[a][b] = roundi(edge.xfade_time * 1000)
	return result


func play(clip: StringName) -> void:
	if not player:
		var errors := PackedStringArray()
		fades = transitions(errors)
		assert(errors.is_empty(), str(errors))
		callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
		active = true
		player = get("parameters/playback")
	if fades.has(current_animation) and fades[current_animation].has(clip):
		player.travel(clip)
	else:
		player.start(clip)
	current_animation = clip
	advance(0.0)
	# O primeiro passo aplica a troca, o segundo consome o reset do novo no.
	advance(0.0)


func is_playing() -> bool:
	return get_animation(current_animation).loop_mode != Animation.LOOP_NONE or current_animation_position < current_animation_length - 0.00001
