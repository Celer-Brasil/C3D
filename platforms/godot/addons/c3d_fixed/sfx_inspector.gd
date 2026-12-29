@tool
extends EditorInspectorPlugin
## Uma previa por recurso. Trocar de selecao remove o player junto com o painel.
const Sound = preload("sfx.gd")


func _can_handle(object: Object) -> bool:
	return object is Sound


func _parse_begin(object: Object) -> void:
	var sound := object as Sound
	var panel := VBoxContainer.new()
	var info := Label.new()
	info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	panel.add_child(info)
	var plot := Control.new()
	plot.custom_minimum_size.y = 66 * EditorInterface.get_editor_scale()
	plot.tooltip_text = "Duração e frequência dos trechos enviados a System.sfx"
	panel.add_child(plot)
	var player := AudioStreamPlayer.new()
	player.volume_db = -10
	panel.add_child(player)
	var row := HBoxContainer.new()
	panel.add_child(row)
	for label in ["Godot","S31","Parar"]:
		var button := Button.new()
		button.text = label
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(button)
		button.pressed.connect(func():
			player.stop()
			plot.queue_redraw()
			if label != "Parar":
				player.stream = sound.stream(label == "S31")
				if player.stream:
					player.play())
	plot.draw.connect(_draw.bind(sound,plot,info))
	sound.changed.connect(plot.queue_redraw)
	add_custom_control(panel)


func _draw(sound: Sound, plot: Control, info: Label) -> void:
	var errors := PackedStringArray()
	var data := sound.describe(errors,"C3D")
	plot.draw_rect(Rect2(Vector2.ZERO,plot.size),Color("102434"))
	if errors:
		info.text = errors[0]
		return
	info.text = "C3D   /   %d ms    ·    %d de 24 trechos" % [data.ms,sound.tones.size()]
	var x := 0.0
	var peak := 1
	for t in sound.tones:
		peak = maxi(peak,t.x)
	for t in sound.tones:
		var w: float = plot.size.x*t.y/data.ms
		var h := (plot.size.y-8)*sqrt(float(t.x)/peak)
		if t.x:
			plot.draw_rect(Rect2(x,plot.size.y-h,maxf(1,w-1),h),Color("58d2c3"))
		else:
			plot.draw_rect(Rect2(x,plot.size.y-2,w,2),Color("dfaa57"))
		x += w


func _parse_property(_object: Object, _type: Variant.Type, property: String,
		_hint: PropertyHint, _hint_string: String, _usage: int, _wide: bool) -> bool:
	if property != "tones":
		return false
	add_property_editor(property,preload("sfx_editor.gd").new(),false,"Trechos")
	return true
