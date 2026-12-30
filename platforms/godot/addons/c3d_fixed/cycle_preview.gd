@tool
extends VBoxContainer
## A régua usa o mesmo índice temporal das regras compiladas.
const Cycle = preload("cycle.gd")
var cycle: Cycle
var sampler := preload("cycles.gd").new()
var track := {}
var elapsed := 0.0
var plot := Control.new()
var info := Label.new()
var play := Button.new()


func _ready() -> void:
	info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(info)
	plot.custom_minimum_size.y = 46*EditorInterface.get_editor_scale()
	plot.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	plot.tooltip_text = "Clique para posicionar o cursor no ciclo"
	plot.draw.connect(_plot)
	plot.gui_input.connect(_seek)
	add_child(plot)
	play.toggle_mode = true
	play.toggled.connect(_toggle)
	add_child(play)
	cycle.changed.connect(refresh)
	refresh()


func _toggle(running: bool) -> void:
	set_process(running)
	play.text = "Pausar" if running else "Ensaiar ciclo"


func refresh() -> void:
	var errors := PackedStringArray()
	track = cycle.describe(2147483647,errors)
	play.disabled = track.is_empty()
	play.button_pressed = false
	_toggle(false)
	elapsed = 0.0
	if errors:
		info.text = errors[0]
	plot.queue_redraw()


func _process(delta: float) -> void:
	if track and is_visible_in_tree():
		elapsed = fposmod(elapsed+1000.0*delta,track.duration)
		plot.queue_redraw()


func _seek(event: InputEvent) -> void:
	if track and event is InputEventMouseButton and event.pressed and event.button_index==MOUSE_BUTTON_LEFT:
		play.button_pressed = false
		elapsed = clampf(event.position.x/plot.size.x*track.duration,0.0,track.duration-1.0)
		plot.queue_redraw()


func _plot() -> void:
	plot.draw_rect(Rect2(Vector2.ZERO,plot.size),Color("14252e"))
	if not track:
		return
	var current := sampler.cycle_index(track,int(elapsed))
	info.text = "Canal %d   ·   %d de %d   ·   %d ms" % [track.channels[current],current+1,track.ends.size(),track.duration]
	var x := 0.0
	var scale_x: float = plot.size.x/track.duration
	var font := get_theme_default_font()
	var fs := get_theme_default_font_size()
	for i in track.ends.size():
		var end: float = track.ends[i]*scale_x
		var w := end-x
		var ink := Color("ffbf63") if i==current else Color("52c8c0")
		plot.draw_rect(Rect2(x,2,maxf(1,w-2),plot.size.y-4),ink)
		var text := str(track.channels[i])
		if w>font.get_string_size(text,HORIZONTAL_ALIGNMENT_LEFT,-1,fs).x+4:
			plot.draw_string(font,Vector2(x,plot.size.y*0.5+fs*0.35),text,HORIZONTAL_ALIGNMENT_CENTER,w-2,fs,Color("102431"))
		x = end
	plot.draw_rect(Rect2(elapsed*scale_x,0,2,plot.size.y),Color.WHITE)
