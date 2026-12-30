@tool
extends AcceptDialog
## Non-destructive preview. Only _save writes an asset.
const Transfer = preload("retarget.gd")
const Builder = preload("rig_builder.gd")
const View = preload("rig_view.gd")
const Mapping = preload("rig_map.gd")

var source := View.new()
var result := View.new()
var mapping := Mapping.new()
var source_path := ""
var target_path := ""
var source_label := Label.new()
var targets := OptionButton.new()
var forward := OptionButton.new()
var fit := CheckBox.new()
var add_bone := Button.new()
var remove_bone := Button.new()
var update := Button.new()
var clips := ItemList.new()
var search := LineEdit.new()
var total := Label.new()
var stats := Label.new()
var status := Label.new()
var fps := SpinBox.new()
var loop := CheckBox.new()
var bones := CheckBox.new()
var scrub := HSlider.new()
var play := Button.new()
var speed := OptionButton.new()
var clock := Label.new()
var save_clip := Button.new()
var save_actor := Button.new()
var picker := FileDialog.new()
var action := ""
var player: AnimationPlayer
var clip: Animation
var selected := ""
var elapsed := 0.0
var running := false
var valid := false
var unit := 1.0


func _button(parent: Control, text: String, callback: Callable, button := Button.new()) -> Button:
	button.text = text
	button.pressed.connect(callback)
	parent.add_child(button)
	return button


func _label(parent: Control, text: String, label := Label.new()) -> Label:
	label.text = text
	parent.add_child(label)
	return label


func _row(parent: Control) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation",roundi(6*unit))
	parent.add_child(row)
	return row


func _heading(parent: Control, caption: String, color := Color("87dace")) -> void:
	var label := _label(parent,caption)
	label.add_theme_color_override("font_color",color)
	label.add_theme_font_size_override("font_size",roundi(14*unit))


func _ready() -> void:
	name = "C3DRigStudio"
	title = "C3D  /  Esqueleto e animações"
	get_ok_button().text = "Fechar"
	unresizable = false
	unit = EditorInterface.get_editor_scale()
	var body := VBoxContainer.new()
	body.add_theme_constant_override("separation",roundi(9*unit))
	add_child(body)
	var top := _row(body)
	_button(top,"Abrir origem…",_pick.bind("source")).icon = get_theme_icon("Folder","EditorIcons")
	_label(top,"ZIP da UAL2, GLB ou cena Godot",source_label)
	source_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	source_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_label(top,"Destino")
	top.add_child(targets)
	targets.custom_minimum_size.x = 184*unit
	targets.fit_to_longest_item = false
	targets.item_selected.connect(_choose_target)
	_button(top,"Abrir ator…",_pick.bind("target"))
	body.add_child(HSeparator.new())
	var columns := _row(body)
	columns.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var left := VBoxContainer.new()
	left.custom_minimum_size.x = 202*unit
	columns.add_child(left)
	_heading(left,"ANIMAÇÕES")
	left.add_child(search)
	search.placeholder_text = "Filtrar clipes"
	search.clear_button_enabled = true
	search.text_changed.connect(_filter)
	left.add_child(clips)
	clips.size_flags_vertical = Control.SIZE_EXPAND_FILL
	clips.item_selected.connect(_choose_clip)
	_label(left,"Sem clipes",total)
	columns.add_child(VSeparator.new())
	var center := VBoxContainer.new()
	center.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	center.custom_minimum_size.x = 396*unit
	columns.add_child(center)
	var views := _row(center)
	views.size_flags_vertical = Control.SIZE_EXPAND_FILL
	views.custom_minimum_size.y = 202*unit
	for view in [source,result]:
		var section := VBoxContainer.new()
		section.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		views.add_child(section)
		if view==result:
			view.accent = Color("ffcd89")
		_heading(section,"ORIGINAL" if view==source else "C3D",view.accent)
		section.add_child(view)
		view.orbit.connect(_orbit)
	var tools := _row(center)
	tools.add_child(bones)
	bones.text = "Ossos"
	bones.toggled.connect(_show_bones)
	_button(tools,"Centralizar",_center)
	_label(tools,"",clock)
	clock.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	clock.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	center.add_child(scrub)
	scrub.step = 0.001
	scrub.value_changed.connect(func(value: float): _run(false); seek(value))
	var transport := _row(center)
	_button(transport,"Reproduzir",_toggle,play)
	play.custom_minimum_size.x = 103*unit
	_button(transport,"−1",_step.bind(-1)).tooltip_text = "Quadro anterior"
	_button(transport,"+1",_step.bind(1)).tooltip_text = "Próximo quadro"
	transport.add_child(speed)
	for rate in ["0,25×","0,5×","1×","2×"]:
		speed.add_item(rate)
	speed.select(2)
	transport.add_child(loop)
	loop.text = "Ciclo"
	loop.toggled.connect(func(_on: bool): _bake())
	_label(transport,"FPS")
	transport.add_child(fps)
	fps.min_value = 1
	fps.max_value = 60
	fps.value = 15
	fps.value_changed.connect(func(_value: float): _bake())
	_label(center,"Arraste para girar. Use a roda para aproximar.",stats)
	stats.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	stats.custom_minimum_size.y = 43*unit
	columns.add_child(VSeparator.new())
	var right := VBoxContainer.new()
	right.custom_minimum_size.x = 314*unit
	columns.add_child(right)
	_heading(right,"MAPA DE OSSOS")
	var profile := _row(right)
	_button(profile,"Automático",_auto_map)
	_button(profile,"Carregar…",_pick.bind("profile")).tooltip_text = "Abrir perfil JSON"
	_button(profile,"Salvar…",_pick.bind("map")).tooltip_text = "Salvar perfil JSON"
	right.add_child(mapping)
	mapping.changed.connect(_invalidate)
	mapping.pair_selected.connect(_pair)
	var edit := _row(right)
	_button(edit,"+ Osso",mapping.append_bone,add_bone)
	_button(edit,"Remover",mapping.remove_bone,remove_bone)
	_label(edit,"Frente")
	edit.add_child(forward)
	forward.add_item("+Z")
	forward.add_item("+X")
	forward.item_selected.connect(func(_id: int): _invalidate())
	right.add_child(fit)
	fit.text = "Reduzir malha se exceder o limite"
	fit.button_pressed = true
	fit.tooltip_text = "Até 2.048 vértices e 4.000 triângulos. A redução pode remover detalhes finos."
	fit.toggled.connect(func(_on: bool): _invalidate())
	_button(right,"Atualizar prévia",preview,update)
	body.add_child(HSeparator.new())
	var footer := _row(body)
	_label(footer,"Abra uma origem para começar.",status)
	status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status.custom_minimum_size.y = 44*unit
	_button(footer,"Salvar ator…",_pick.bind("actor"),save_actor)
	save_actor.tooltip_text = "Salvar esqueleto simplificado e clipe selecionado como nova cena."
	_button(footer,"Converter clipe…",_pick.bind("clip"),save_clip)
	save_clip.icon = get_theme_icon("Animation","EditorIcons")
	add_child(picker)
	picker.file_selected.connect(_file_selected)
	visibility_changed.connect(_visibility)
	_buttons()
	_run(false)


func open_studio() -> void:
	targets.clear()
	_add_target("","Novo ator simplificado")
	for path in ProjectSettings.get_setting("c3d_fixed/actors",PackedStringArray()):
		_add_target(path)
	targets.select(0)
	popup_centered_clamped(Vector2i(Vector2(1270,735)*unit),0.95)


func _add_target(path: String, caption := "") -> int:
	for i in targets.item_count:
		if targets.get_item_metadata(i)==path:
			return i
	var index := targets.item_count
	targets.add_item(caption if caption else path.get_file().get_basename().capitalize())
	targets.set_item_metadata(index,path)
	targets.set_item_tooltip(index,path)
	return index


func _visibility() -> void:
	if visible:
		return
	_run(false)
	source.clear()
	result.clear()
	player = null
	clip = null
	valid = false
	source_path = ""
	elapsed = 0.0
	target_path = ""
	selected = ""
	source_label.text = "ZIP da UAL2, GLB ou cena Godot"
	source_label.tooltip_text = ""
	mapping.clear()
	search.clear()
	clips.clear()
	total.text = "Sem clipes"
	stats.text = "Arraste para girar. Use a roda para aproximar."
	_message("Abra uma origem para começar.")
	_buttons()


func _message(text: String, warning := false) -> void:
	status.text = text
	status.tooltip_text = text
	status.add_theme_color_override("font_color",Color("ffaf89") if warning else Color("a1dfcc"))


func _buttons() -> void:
	var creating := target_path.is_empty()
	if selected.is_empty():
		scrub.set_value_no_signal(0)
		clock.text = ""
	play.disabled = selected.is_empty()
	scrub.editable = not play.disabled
	save_clip.disabled = not valid or not clip
	save_actor.disabled = not creating or not valid
	add_bone.disabled = not creating or not source.rig
	remove_bone.disabled = add_bone.disabled
	fit.disabled = not creating
	update.disabled = not source.rig


func _pick(kind: String) -> void:
	action = kind
	var saving := kind in ["actor","map","clip"]
	_run(false)
	picker.access = FileDialog.ACCESS_RESOURCES if saving or kind=="target" else FileDialog.ACCESS_FILESYSTEM
	picker.file_mode = FileDialog.FILE_MODE_SAVE_FILE if saving else FileDialog.FILE_MODE_OPEN_FILE
	picker.filters = PackedStringArray([{"source":"*.zip,*.glb,*.tscn ; UAL2, GLB ou cena","profile":"*.json ; Perfil",
		"map":"*.json ; Perfil","actor":"*.tscn ; Ator","target":"*.tscn ; Ator","clip":"*.tres ; Animação"}[kind]])
	picker.title = {"source":"Abrir origem","profile":"Carregar perfil","map":"Salvar perfil",
		"actor":"Salvar ator simplificado","target":"Abrir ator C3D","clip":"Converter animação"}[kind]
	if saving:
		picker.current_dir = "res://"
	picker.current_file = {"map":"perfil.json","actor":"ator.tscn","clip":selected.validate_filename()+".tres"}.get(kind,"")
	picker.popup_centered_clamped(Vector2i(Vector2(860,565)*unit))


func _file_selected(path: String) -> void:
	match action:
		"source": load_source(path)
		"target": _choose_target(_add_target(path))
		"profile": load_profile(path)
		_: _save(path,action)



func load_source(path: String) -> void:
	path = ProjectSettings.localize_path(path)
	var scene := Transfer.read_scene(path)
	var rig := Transfer.skeleton(scene) if scene else null
	if not rig or not rig.get_bone_count():
		if scene:
			scene.free()
		_message("Use um ZIP Source da UAL2, GLB ou TSCN com um único esqueleto.",true)
		return
	_run(false)
	source.display(scene,rig)
	source_path = path
	source_label.text = path.get_file()
	source_label.tooltip_text = path
	var players := scene.find_children("*","AnimationPlayer")
	player = players[0] if players.size()==1 else null
	selected = ""
	search.clear()
	_filter("")
	if clips.item_count:
		clips.select(0)
		_select_name(clips.get_item_text(0))
	_center()
	_auto_map()


func _choose_target(index: int) -> void:
	var path: String = targets.get_item_metadata(index)
	if path:
		var scene := Transfer.read_scene(path)
		var rig := Transfer.skeleton(scene) if scene else null
		if not rig or rig.name!=&"Esqueleto" or rig.get_parent()!=scene or rig.get_bone_count() not in range(1,25):
			if scene:
				scene.free()
			_message("O ator precisa de um filho Esqueleto com 1 a 24 ossos.",true)
			targets.select(_add_target(target_path))
			return
		result.display(scene,rig)
	else:
		result.clear()
	targets.select(index)
	target_path = path
	_auto_map()


func _auto_map() -> void:
	_buttons()
	if not source.rig:
		_message("Abra uma origem para começar.")
		return
	var config := {"bones":{}}
	if target_path:
		config = result.rig.get_meta("c3d_profile",{})
		var profiles: Dictionary = ProjectSettings.get_setting("c3d_fixed/rig_profiles",{})
		if target_path in profiles:
			config = Transfer.profile(profiles[target_path])
	else:
		for name in Transfer.HUMANOID:
			if source.rig.find_bone(name)>=0:
				config.bones[name] = name
		if config.bones.is_empty():
			for i in mini(24,source.rig.get_bone_count()):
				var key := source.rig.get_bone_name(i)
				config.bones[key] = str(key)
	_apply_profile(config)


func load_profile(path: String) -> void:
	if not source.rig:
		_message("Abra uma origem antes de carregar o perfil.",true)
		return
	var config := Transfer.profile(path)
	if config.is_empty():
		_message("Perfil inválido. Confira bones, down e forward.",true)
		return
	if target_path:
		for i in result.rig.get_bone_count():
			if not config.bones.has(result.rig.get_bone_name(i)):
				_message("Perfil incompatível com o destino. Falta "+result.rig.get_bone_name(i)+".",true)
				return
	_apply_profile(config)


func _apply_profile(config: Dictionary) -> void:
	forward.select(1 if config.get("forward","+Z")=="+X" else 0)
	mapping.populate(source.rig,result.rig if target_path else null,config)
	preview()


func _invalidate() -> void:
	valid = false
	clip = null
	_run(false)
	if target_path.is_empty():
		result.clear()
	elif result.rig:
		result.rig.reset_bone_poses()
		result.refresh()
	stats.text = "Até 24 ossos, 2.048 vértices e 4.000 triângulos."
	_buttons()
	_message("Mapa alterado. Atualize a prévia para conferir o resultado.")


func _profile() -> Dictionary:
	var config := mapping.profile(forward.get_item_text(forward.selected))
	if config.is_empty():
		_message(mapping.error,true)
	return config


func preview() -> void:
	_invalidate()
	if not source.rig:
		return
	var config := _profile()
	if config.is_empty():
		return
	source.front_z = config.forward=="+Z"
	source.frame()
	if target_path.is_empty():
		var builder := Builder.new()
		var actor := builder.build(source.actor,config,fit.button_pressed)
		if not actor:
			_message(builder.error,true)
			return
		result.display(actor,actor.get_node("Esqueleto"))
	# Reject bad mappings even for skeletons with no animations.
	if Transfer.prepare(source.rig,result.rig,config).is_empty():
		_message("Confira a hierarquia, as bases de repouso e a escala da origem.",true)
		return
	stats.text = "%d → %d ossos     •     %s" % [source.rig.get_bone_count(),result.rig.get_bone_count(),_geometry()]
	valid = true
	_buttons()
	_bake()
	mapping.highlight()


func _geometry() -> String:
	var vertices := 0
	var faces := 0
	for body in result.actor.find_children("*","MeshInstance3D"):
		var mesh := body.mesh as Mesh
		if mesh:
			for i in mesh.get_surface_count():
				vertices += mesh.surface_get_array_len(i)
				faces += int(maxi(0,mesh.surface_get_array_index_len(i))/3.0)
	return "%d vértices     •     %d triângulos" % [vertices,faces]


func _filter(text: String) -> void:
	clips.clear()
	if not player:
		total.text = "Sem clipes"
		return
	for name in player.get_animation_list():
		if name==&"RESET" or (not text.is_empty() and not str(name).containsn(text)):
			continue
		var i := clips.add_item(name)
		clips.set_item_tooltip(i,"%s  ·  %.2f s" % [name,player.get_animation(name).length])
		if name==selected:
			clips.select(i)
	total.text = "1 clipe" if clips.item_count==1 else "%d clipes" % clips.item_count


func _select_name(key: String) -> void:
	selected = key
	loop.set_pressed_no_signal(key.ends_with("_Loop") or player.get_animation(key).loop_mode==Animation.LOOP_LINEAR)
	elapsed = 0.0
	player.play(selected)
	scrub.max_value = player.get_animation(selected).length
	seek(0)


func _choose_clip(index: int) -> void:
	_select_name(clips.get_item_text(index))
	_bake()


func _bake() -> void:
	clip = null
	if not player or selected.is_empty():
		_message("Sem clipes. Salve o ator ou abra uma origem com um AnimationPlayer.",true)
		_buttons()
		return
	if valid:
		var config := _profile()
		if config.is_empty():
			_invalidate()
			return
		clip = Transfer.bake(source.rig,player,result.rig,config,selected,int(fps.value),loop.button_pressed)
		if not clip:
			_message("Falha na conversão. Confira a raiz e o limite de 3.601 poses.",true)
		else:
			_message("%s   ·   %d poses   ·   %.3f s" % [selected,clip.track_get_key_count(0),clip.length])
	player.play(selected)
	scrub.max_value = clip.length if clip else player.get_animation(selected).length
	_buttons()
	seek(minf(elapsed,scrub.max_value))


func seek(time: float) -> void:
	if not player or selected.is_empty():
		return
	elapsed = clampf(time,0.0,scrub.max_value)
	scrub.set_value_no_signal(elapsed)
	var phase := elapsed/maxf(0.001,scrub.max_value)
	player.seek(phase*player.get_animation(selected).length,true,true)
	source.refresh()
	if clip:
		# Fixed ordering from Transfer.new_clip. No library or edit to the target scene.
		result.rig.set_bone_pose_position(0,clip.position_track_interpolate(0,elapsed))
		for i in result.rig.get_bone_count():
			result.rig.set_bone_pose_rotation(i,clip.rotation_track_interpolate(i+1,elapsed))
		result.refresh()
	clock.text = "%.3f / %.3f s" % [elapsed,scrub.max_value]


func _toggle() -> void:
	if not running and elapsed>=scrub.max_value:
		seek(0)
	_run(not running)


func _run(on: bool) -> void:
	running = on
	play.text = "Pausar" if on else "Reproduzir"
	set_process(on)


func _process(delta: float) -> void:
	if not running or not player:
		return
	var next: float = elapsed+delta*[0.25,0.5,1.0,2.0][speed.selected]
	if next>=scrub.max_value:
		if loop.button_pressed:
			next = fposmod(next,scrub.max_value)
		else:
			_run(false)
	seek(next)


func _step(direction: int) -> void:
	_run(false)
	seek(elapsed+direction/fps.value)


func _orbit(delta: Vector2, factor: float) -> void:
	for view in [source,result]:
		view.yaw -= delta.x
		view.pitch = clampf(view.pitch+delta.y,-1.35,1.35)
		view.zoom = clampf(view.zoom*factor,0.35,3.0)
		view.frame()


func _center() -> void:
	for view in [source,result]:
		view.yaw = 0.58
		view.pitch = 0.13
		view.zoom = 1.0
		view.frame()


func _show_bones(on: bool) -> void:
	for view in [source,result]:
		view.skeleton_visible = on
		view.refresh()


func _pair(key: String, original: String) -> void:
	source.highlighted = source.rig.find_bone(original) if source.rig else -1
	result.highlighted = result.rig.find_bone(key) if result.rig else -1
	_show_bones(bones.button_pressed)


func _save(path: String, kind: String) -> bool:
	var suffix: String = {"actor":"tscn","map":"json","clip":"tres"}[kind]
	if not path.begins_with("res://") or path.get_extension()!=suffix or ProjectSettings.localize_path(source_path)==path or path==target_path:
		_message("Escolha outro arquivo ."+suffix+" dentro do projeto.",true)
		return false
	var code := ERR_INVALID_DATA
	if kind=="map":
		var config := _profile()
		if config.is_empty():
			return false
		var file := FileAccess.open(path,FileAccess.WRITE)
		if file:
			file.store_string(JSON.stringify(config,"  ")+"\n")
			file.flush()
			code = file.get_error()
			file.close()
	elif kind=="clip" and valid and clip:
		code = ResourceSaver.save(clip,path)
	elif kind=="actor" and valid and not target_path:
		# Pack a fresh rest pose, with the selected animation in its own library.
		var copy := result.actor.duplicate() as Node3D
		var rig := copy.get_node("Esqueleto") as Skeleton3D
		rig.owner = copy
		rig.get_node("Modelo").owner = copy
		copy.get_node("AnimationPlayer").owner = copy
		rig.reset_bone_poses()
		var anim := copy.get_node("AnimationPlayer") as AnimationPlayer
		anim.remove_animation_library("")
		var library := AnimationLibrary.new()
		anim.add_animation_library("",library)
		if clip:
			library.add_animation(selected.get_file(),clip.duplicate())
		copy.process_mode = Node.PROCESS_MODE_INHERIT
		anim.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_IDLE
		var packed := PackedScene.new()
		code = packed.pack(copy)
		copy.free()
		if code==OK:
			code = ResourceSaver.save(packed,path)
	if code!=OK:
		_message("Não foi possível salvar. "+error_string(code),true)
		return false
	EditorInterface.get_resource_filesystem().update_file(path)
	_message("Salvo em "+path)
	return true
