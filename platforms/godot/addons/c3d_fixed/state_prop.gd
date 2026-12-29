@tool
extends Node3D
## Instância articulada. Um marco da partida aciona o clipe uma única vez.
@export var flag: StringName:
	set(value):
		flag = value
		update_configuration_warnings()
@export var clip: StringName = &"ativar":
	set(value):
		clip = value
		update_configuration_warnings()

var _initialized := false
var _active := false


func sync(flags: Dictionary) -> void:
	var active := flags.has(str(flag))
	if _initialized and active == _active:
		return
	var player := get_node("AnimationPlayer") as AnimationPlayer
	player.play(clip)
	if not active or not _initialized:
		player.seek(player.current_animation_length if active else 0.0, true)
		player.pause()
	_active = active
	_initialized = true


func _get_configuration_warnings() -> PackedStringArray:
	var warnings: PackedStringArray = []
	if not flag:
		warnings.append("Defina o marco que aciona o objeto.")
	var player := get_node_or_null("AnimationPlayer") as AnimationPlayer
	if not player or not player.has_animation(clip):
		warnings.append("Selecione um clipe do AnimationPlayer.")
	elif player.get_animation(clip).loop_mode != Animation.LOOP_NONE:
		warnings.append("O clipe deve parar no último quadro.")
	if scene_file_path.is_empty():
		warnings.append("Instancie uma cena de objeto articulado.")
	return warnings
