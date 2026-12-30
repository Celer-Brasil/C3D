@tool
extends RefCounted

var errors: PackedStringArray = []
var hud: Array[Dictionary] = []
var audio: Array[Dictionary] = []
var rects: Dictionary = {}


func collect(node: Node, path: String) -> void:
	if node is AudioStreamPlayer:
		_sound(node, path)
	else:
		_control(node, path)


func _sound(player: AudioStreamPlayer, path: String) -> void:
	var clip := player.stream as AudioStreamWAV
	if not clip or clip.format != AudioStreamWAV.FORMAT_16_BITS or clip.loop_mode != AudioStreamWAV.LOOP_DISABLED \
			or clip.mix_rate < 8000 or clip.mix_rate > 48000 or clip.get_length() > 0.25 \
			or player.pitch_scale != 1.0 or player.bus != &"Master":
		errors.append(path + ": use WAV PCM 16 bits 8-48 kHz ate 250 ms sem loop ou pitch, bus Master.")
		return
	audio.append({"path": path, "rate": clip.mix_rate, "channels": 2 if clip.stereo else 1,
		"gain": db_to_linear(player.volume_db), "auto": player.autoplay,
		"pcm": Marshalls.raw_to_base64(clip.data)})


func _control(node: Control, path: String) -> void:
	if node.get_class() not in ["Control", "ColorRect", "Label"] or node.rotation != 0.0 \
			or node.scale != Vector2.ONE or node.clip_contents:
		errors.append(path + ": use Control, ColorRect ou Label sem rotacao, escala ou recorte.")
		return
	var parent: Rect2 = rects.get(node.get_parent(), Rect2(0, 0, 1024, 600))
	var start := parent.position + parent.size * Vector2(node.anchor_left, node.anchor_top) + Vector2(node.offset_left, node.offset_top)
	var end := parent.position + parent.size * Vector2(node.anchor_right, node.anchor_bottom) + Vector2(node.offset_right, node.offset_bottom)
	rects[node] = Rect2(start, end - start)
	var item := {"path": path, "kind": node.get_class(), "visible": node.visible,
		"rect": [roundi(start.x), roundi(start.y), roundi(end.x), roundi(end.y)]}
	if node is Label:
		if node.autowrap_mode != TextServer.AUTOWRAP_OFF or node.horizontal_alignment > 2 or node.vertical_alignment > 2:
			errors.append(path + ": use Label de uma linha, sem justificacao.")
		item.merge({"text": node.text, "size": node.get_theme_font_size("font_size"),
			"color": node.get_theme_color("font_color").to_rgba32(),
			"align": node.horizontal_alignment, "valign": node.vertical_alignment})
	elif node is ColorRect:
		item.color = node.color.to_rgba32()
		item.origin = [parent.position.x, parent.position.y]
		item.position = [start.x - parent.position.x, start.y - parent.position.y]
	hud.append(item)
