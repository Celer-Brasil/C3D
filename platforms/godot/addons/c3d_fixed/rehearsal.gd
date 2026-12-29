@tool
extends AcceptDialog
## Previa independente das cenas salvas. O cursor nao altera a pose do editor.

const Timeline = preload("timeline.gd")
var actors := OptionButton.new()
var clips := ItemList.new()
var stage := SubViewportContainer.new()
var camera := Camera3D.new()
var viewport := SubViewport.new()
var scrub := HSlider.new()
var clock := Label.new()
var play := Button.new()
var speed := OptionButton.new()
var markers := HBoxContainer.new()
var caption := Label.new()
var prop: BoneAttachment3D
var prop_clips := PackedStringArray()
var actor: Node3D
var player: AnimationPlayer
var anim: Animation
var anchors := {}
var elapsed := 0.0
var running := false
var angle := 0.86
var pitch := 0.23
var focus := Vector3.ZERO
var radius := 1.0
var zoom := 1.0


func _ready() -> void:
	title = "C3D  /  Ensaio de animações"
	get_ok_button().text = "Fechar"
	var scale := EditorInterface.get_editor_scale()
	var body := HBoxContainer.new()
	add_child(body)
	body.add_theme_constant_override("separation",roundi(16*scale))
	var side := VBoxContainer.new()
	body.add_child(side)
	side.custom_minimum_size.x = 175*scale
	side.add_child(actors)
	actors.item_selected.connect(select_actor)
	side.add_child(clips)
	clips.size_flags_vertical = Control.SIZE_EXPAND_FILL
	clips.item_selected.connect(select_clip)
	var edit := Button.new()
	edit.text = "Abrir cena"
	edit.pressed.connect(_edit)
	side.add_child(edit)
	var main := VBoxContainer.new()
	body.add_child(main)
	main.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	main.add_child(stage)
	stage.size_flags_vertical = Control.SIZE_EXPAND_FILL
	stage.stretch = true
	stage.tooltip_text = "Arraste para girar. Use a roda do mouse para aproximar."
	stage.gui_input.connect(_orbit)
	viewport.own_world_3d = true
	viewport.msaa_3d = Viewport.MSAA_4X
	stage.add_child(viewport)
	viewport.add_child(camera)
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.current = true
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("102434")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("c1e3ff")
	env.ambient_light_energy = 0.64
	camera.environment = env
	_light(Vector3(-46,42,0),Color("ffe3bb"),1.35)
	_light(Vector3(-28,-141,0),Color("7cefe8"),1.6)
	_floor_grid()
	main.add_child(caption)
	caption.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	main.add_child(markers)
	markers.alignment = BoxContainer.ALIGNMENT_CENTER
	main.add_child(scrub)
	scrub.step = 0.001
	scrub.value_changed.connect(seek)
	scrub.draw.connect(_ticks)
	var row := HBoxContainer.new()
	main.add_child(row)
	row.add_child(play)
	play.custom_minimum_size.x = 103*scale
	play.pressed.connect(_toggle)
	row.add_child(speed)
	for value in ["0,25×","0,5×","1×"]:
		speed.add_item(value)
	speed.select(2)
	for direction in [-1,1]:
		var step := Button.new()
		step.text = "−1 quadro" if direction < 0 else "+1 quadro"
		step.pressed.connect(_step.bind(direction))
		row.add_child(step)
	row.add_child(clock)
	clock.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	clock.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	visibility_changed.connect(_visibility)
	set_process(false)


func _light(angles: Vector3, color: Color, energy: float) -> void:
	var light := DirectionalLight3D.new()
	light.rotation_degrees = angles
	light.light_color = color
	light.light_energy = energy
	viewport.add_child(light)


func _floor_grid() -> void:
	var lines := ImmediateMesh.new()
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	lines.surface_begin(Mesh.PRIMITIVE_LINES,mat)
	for i in range(-16,17):
		lines.surface_set_color(Color("477787") if i == 0 else Color("1d3b4a"))
		for z in [-4,4]:
			lines.surface_add_vertex(Vector3(i*0.25,0,z))
		for x in [-4,4]:
			lines.surface_add_vertex(Vector3(x,0,i*0.25))
	lines.surface_end()
	var mesh := MeshInstance3D.new()
	mesh.mesh = lines
	viewport.add_child(mesh)


func show_actors(paths: PackedStringArray) -> void:
	actors.clear()
	var scene := EditorInterface.get_edited_scene_root()
	for path in paths:
		actors.add_item(path.get_file().get_basename().capitalize())
		actors.set_item_metadata(actors.item_count-1,path)
		if scene and scene.scene_file_path == path:
			actors.select(actors.item_count-1)
	if actors.item_count:
		popup_centered_clamped(Vector2i(Vector2(910,625)*EditorInterface.get_editor_scale()))
		select_actor(actors.selected)


func _visibility() -> void:
	if not visible:
		_clear_actor()
		viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED


func _edit() -> void:
	var path: String = actors.get_selected_metadata()
	hide()
	EditorInterface.open_scene_from_path(path)


func _clear_actor() -> void:
	_run(false)
	if actor:
		actor.free()
	actor = null
	prop = null
	player = null
	anim = null
	clips.clear()
	_clear_markers()


## Acessorio somente da previa. Nao altera o esqueleto da cena aberta.
func _attach_prop() -> void:
	var settings: Dictionary = ProjectSettings.get_setting("c3d_fixed/props",{})
	if not settings.has(actor.scene_file_path):
		return
	var data: Dictionary = settings[actor.scene_file_path]
	var rig := actor.get_node("Esqueleto") as Skeleton3D
	var bone: String = data.get("bone","")
	var path: String = data.get("scene","")
	if rig.find_bone(bone) < 0 or not ResourceLoader.exists(path,"PackedScene"):
		push_warning("C3D: confira o osso e a cena em c3d_fixed/props para " + actor.scene_file_path)
		return
	prop_clips = PackedStringArray(data.get("clips",[]))
	prop = BoneAttachment3D.new()
	rig.add_child(prop)
	prop.bone_name = bone
	prop.add_child((load(path) as PackedScene).instantiate())


func select_actor(index: int) -> void:
	_clear_actor()
	actors.select(index)
	var scene := load(actors.get_item_metadata(index)) as PackedScene
	actor = scene.instantiate()
	viewport.add_child(actor)
	_attach_prop()
	player = actor.get_node("AnimationPlayer")
	player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	var box: AABB = actor.get_node("Esqueleto/Modelo").get_aabb()
	focus = Vector3(0,box.get_center().y,0)
	radius = maxf(box.size.y,box.size.x) * 1.35
	zoom = 1.0
	_frame()
	var initial := 0
	for key in player.get_animation_list():
		if key == &"RESET":
			continue
		clips.add_item(key)
		if key == &"ataca" or key == &"corre":
			initial = clips.item_count-1
	if clips.item_count:
		select_clip(initial)


func _clear_markers() -> void:
	for child in markers.get_children():
		markers.remove_child(child)
		child.queue_free()
	for ring in anchors.values():
		ring.free()
	anchors.clear()


func select_clip(index: int) -> void:
	clips.select(index)
	_clear_markers()
	var key := clips.get_item_text(index)
	if prop:
		prop.visible = prop_clips.is_empty() or key in prop_clips
	anim = player.get_animation(key)
	player.play(key)
	scrub.max_value = anim.length
	caption.text = "%s   /   %d fps   ·   %d quadros   ·   %s" % [key,Timeline.fps(anim),
		Timeline.frames(anim),"Ciclo" if anim.loop_mode else "Uma vez"]
	var rig := actor.get_node("Esqueleto") as Skeleton3D
	for mark in anim.get_marker_names():
		var time := anim.get_marker_time(mark)
		var color := anim.get_marker_color(mark)
		var jump := Button.new()
		jump.text = "%s   %d ms" % [mark,roundi(time*1000)]
		jump.add_theme_color_override("font_color",color)
		jump.pressed.connect(seek.bind(time))
		markers.add_child(jump)
		var bone := rig.find_bone(mark)
		if bone >= 0:
			var p := Timeline.anchor(rig,anim,bone,time)
			var ring := MeshInstance3D.new()
			var torus := TorusMesh.new()
			torus.outer_radius = 0.121
			torus.inner_radius = 0.095
			ring.mesh = torus
			var mat := StandardMaterial3D.new()
			mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			mat.albedo_color = color
			ring.material_override = mat
			ring.position = Vector3(p[0],0.016,-p[1])
			viewport.add_child(ring)
			anchors[mark] = ring
	scrub.queue_redraw()
	seek(0)
	_run(true)


func _ticks() -> void:
	if not anim:
		return
	var half := scrub.get_theme_icon("grabber").get_width()*0.5
	for mark in anim.get_marker_names():
		var x := half + (scrub.size.x-2*half)*anim.get_marker_time(mark)/anim.length
		scrub.draw_line(Vector2(x,0),Vector2(x,scrub.size.y),anim.get_marker_color(mark),2)


func _orbit(event: InputEvent) -> void:
	if event is InputEventMouseMotion and event.button_mask & MOUSE_BUTTON_MASK_LEFT:
		angle -= event.relative.x*0.009
		pitch = clampf(pitch + event.relative.y*0.009,-0.1,1.52)
	elif event is InputEventMouseButton and event.pressed:
		if event.button_index == MOUSE_BUTTON_WHEEL_UP:
			zoom = maxf(0.4,zoom/1.1)
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			zoom = minf(2.5,zoom*1.1)
	_frame()


func _frame() -> void:
	camera.size = radius*zoom
	camera.position = focus + Vector3(cos(angle)*cos(pitch),sin(pitch),sin(angle)*cos(pitch))*6
	camera.look_at(focus)
	viewport.render_target_update_mode = SubViewport.UPDATE_ONCE


func _run(on: bool) -> void:
	running = on
	play.text = "Pausar" if on else "Reproduzir"
	set_process(on)


func _toggle() -> void:
	if not anim:
		return
	if elapsed >= anim.length:
		_pose(0)
	_run(not running)


func _step(direction: int) -> void:
	if anim:
		seek((roundi(elapsed*Timeline.fps(anim))+direction)/float(Timeline.fps(anim)))


func seek(time: float) -> void:
	_run(false)
	if anim:
		_pose(clampf(time,0,anim.length))


func _pose(time: float) -> void:
	elapsed = time
	scrub.set_value_no_signal(time)
	player.seek(time,true,true)
	clock.text = "%d / %d ms" % [roundi(time*1000),roundi(anim.length*1000)]
	for mark in anchors:
		var since := time-anim.get_marker_time(mark)
		if since < 0 and anim.loop_mode:
			since += anim.length
		anchors[mark].visible = since >= 0 and since < 0.125
	viewport.render_target_update_mode = SubViewport.UPDATE_ONCE


func _process(delta: float) -> void:
	if not running or not anim:
		return
	var t: float = elapsed + delta*[0.25,0.5,1.0][speed.selected]
	if t >= anim.length and not anim.loop_mode:
		seek(anim.length)
	else:
		_pose(fmod(t,anim.length))
