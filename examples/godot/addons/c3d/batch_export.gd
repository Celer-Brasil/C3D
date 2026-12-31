@tool
extends AcceptDialog

# A exportação roda fora do editor. Ler os dois pipes sem bloquear a interface.
const TARGETS := ["CelerOS S31", "Linux", "Windows", "Android de teste"]
const FLAGS := ["--zip", "--linux", "--windows", "--android"]
const SUFFIXES := [".zip", ".x86_64", ".exe", ".apk"]
var folder := LineEdit.new()
var choose := Button.new()
var renderer := OptionButton.new()
var native_app := CheckBox.new()
var native_physics := CheckBox.new()
var touch := LineEdit.new()
var settings := preload("export_settings.gd").new()
var save := Button.new()
var paths := Button.new()
var invalid := false
var export_button := Button.new()
var report := TextEdit.new()
var picker := EditorFileDialog.new()
var overwrite := ConfirmationDialog.new()
var targets: Array[CheckBox] = []
var queue: Array[int] = []
var child := {}
var failures := 0
var destination := ""
var project := ""
var current := -1
var log_bytes := PackedByteArray()
var cli := ""
var python := ""


func _ready() -> void:
	title = "C3D · Exportar projeto"
	ok_button_text = "Fechar"
	exclusive = false
	set_process(false)
	var panel := VBoxContainer.new()
	panel.add_theme_constant_override("separation", 10)
	add_child(panel)
	var description := Label.new()
	description.text = "Exporta o projeto salvo. Escolha uma pasta de saída fora do projeto."
	panel.add_child(description)
	var path := HBoxContainer.new()
	panel.add_child(path)
	folder.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	folder.placeholder_text = "Pasta de saída"
	path.add_child(folder)
	choose.text = "Procurar…"
	path.add_child(choose)
	picker.file_mode = EditorFileDialog.FILE_MODE_OPEN_DIR
	picker.access = EditorFileDialog.ACCESS_FILESYSTEM
	add_child(picker)
	choose.pressed.connect(func(): picker.popup_centered_ratio(0.65))
	picker.dir_selected.connect(func(value: String): folder.text = value)
	var options := HBoxContainer.new()
	panel.add_child(options)
	for name_ in TARGETS:
		var option := CheckBox.new()
		option.text = name_
		option.button_pressed = true
		targets.append(option)
		options.add_child(option)
	var s31 := HBoxContainer.new()
	panel.add_child(s31)
	native_physics.text = "S31 · Física 2D nativa"
	native_physics.tooltip_text = "Opcional para cenas 2D sem corpos rígidos. Requer SDK CelerOS, uma cena com formas fixas e sem autoload."
	s31.add_child(native_physics)
	native_app.text = "Jogo em C++ (APP1)"
	native_app.tooltip_text = "Compila os scripts e a árvore com GDNC para a S31. Requer o SDK CelerOS. Aceita um subconjunto 2D e 3D com Bullet."
	s31.add_child(native_app)
	for option in [native_app, native_physics]:
		option.toggled.connect(func(_enabled: bool): _options(false))
	touch.placeholder_text = "Ações de toque opcionais · move_left,move_right:jump"
	touch.tooltip_text = "Ações do InputMap para S31 e Android. Separe os lados por dois-pontos e os botões por vírgulas. Use + para ações simultâneas em APP1, ES5 e Android."
	touch.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s31.add_child(touch)
	panel.add_child(settings)
	for index in [0, 3]:
		targets[index].toggled.connect(func(_enabled: bool): _options(false))
	var actions := HBoxContainer.new()
	panel.add_child(actions)
	renderer.add_item("Android · Usar configuração do projeto")
	renderer.add_item("Android · Mobile (Vulkan)")
	renderer.add_item("Android · Compatibilidade (OpenGL ES)")
	actions.add_child(renderer)
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	actions.add_child(spacer)
	paths.text = "Ferramentas"
	paths.toggle_mode = true
	paths.toggled.connect(func(on: bool): settings.tools.visible = on)
	actions.add_child(paths)
	save.text = "Salvar opções"
	save.tooltip_text = "Grava c3d.export.json no projeto. Os caminhos das ferramentas ficam no editor deste computador."
	save.pressed.connect(_save)
	actions.add_child(save)
	export_button.text = "Exportar selecionados"
	export_button.pressed.connect(_prepare)
	actions.add_child(export_button)
	report.editable = false
	report.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	report.size_flags_vertical = Control.SIZE_EXPAND_FILL
	report.custom_minimum_size.y = 160
	panel.add_child(report)
	add_child(overwrite)
	overwrite.title = "Substituir arquivos existentes?"
	overwrite.ok_button_text = "Substituir e exportar"
	overwrite.confirmed.connect(_start)
	var data := settings.read_options()
	invalid = data.has("error")
	if invalid:
		report.text = data.error
		save.disabled = true
		export_button.disabled = true
		return
	native_app.button_pressed = data.get("runtime") == "app1"
	native_physics.button_pressed = data.get("runtime") == "physics2d"
	touch.text = data.get("touch", "")
	renderer.select(settings.RENDERERS.find(data.get("android_renderer", "")))
	_options(false)


func _profile() -> Dictionary:
	var runtime := "app1" if native_app.button_pressed else ("physics2d" if native_physics.button_pressed else "default")
	return settings.options(runtime, touch.text.strip_edges(), renderer.selected)


func _save() -> void:
	var error := settings.save_options(_profile())
	report.text = error if error else "Opções salvas em res://c3d.export.json. Caminhos locais salvos no editor."


func open() -> void:
	project = ProjectSettings.globalize_path("res://").trim_suffix("/")
	if folder.text.is_empty():
		folder.text = project.get_base_dir().path_join(project.get_file() + "-build")
	popup_centered_clamped(Vector2i(900, 560))
	if is_embedded():
		position = (Vector2i(get_parent().get_viewport().get_visible_rect().size) - size) / 2


func _output(index: int) -> String:
	return destination.path_join(project.get_file() + SUFFIXES[index])


func _prepare() -> void:
	if invalid or not child.is_empty():
		return
	if EditorInterface.get_unsaved_scenes().size() > 0:
		report.text = "Salve as cenas abertas antes de exportar."
		return
	var root := settings.path("C3D_ROOT")
	if root.is_empty():
		root = project.path_join("../..").simplify_path()
	cli = root.path_join("platforms/godot/export.py")
	if not FileAccess.file_exists(cli):
		paths.button_pressed = true
		report.text = "Em Ferramentas, escolha a pasta da C3D que contém platforms/godot/export.py."
		return
	python = root.path_join(".venv/bin/python")
	if not FileAccess.file_exists(python):
		python = "python3"
	destination = folder.text.strip_edges().simplify_path().trim_suffix("/")
	if not destination.is_absolute_path() or destination == project or destination.begins_with(project + "/"):
		report.text = "Escolha uma pasta absoluta fora do projeto."
		return
	queue.clear()
	var existing := PackedStringArray()
	for i in targets.size():
		if targets[i].button_pressed:
			queue.append(i)
			if FileAccess.file_exists(_output(i)):
				existing.append(_output(i))
	if queue.is_empty():
		report.text = "Selecione ao menos uma plataforma."
	elif not existing.is_empty():
		overwrite.dialog_text = "\n".join(existing)
		overwrite.popup_centered()
	else:
		_start()


func _options(busy: bool) -> void:
	var locked: bool = busy or not targets[0].button_pressed
	native_app.disabled = locked or native_physics.button_pressed
	native_physics.disabled = locked or native_app.button_pressed
	touch.editable = not busy and (targets[0].button_pressed or targets[3].button_pressed)
	settings.lock(busy, targets[0].button_pressed and native_app.button_pressed)
	renderer.disabled = busy or not targets[3].button_pressed


func _lock(busy: bool) -> void:
	_options(busy)
	for item in targets:
		item.disabled = busy
	choose.disabled = busy
	folder.editable = not busy
	export_button.disabled = busy
	save.disabled = busy
	ok_button_text = "Ocultar" if busy else "Fechar"
	set_process(busy)


func _start() -> void:
	failures = 0
	report.text = ""
	_lock(true)
	_next()


func _next() -> void:
	while not queue.is_empty():
		current = queue.pop_front()
		report.text += "Exportando %s…  " % TARGETS[current]
		log_bytes.clear()
		var args := PackedStringArray([cli, project, "--godot", OS.get_executable_path(), FLAGS[current], _output(current)])
		if FLAGS[current] in ["--zip", "--android"]:
			args.append_array(["--options-json", JSON.stringify(_profile())])
		if FLAGS[current] == "--zip" and native_app.button_pressed and settings.path("GDNC"):
			args.append_array(["--gdnc", settings.path("GDNC")])
		child = OS.execute_with_pipe(python, args, false)
		if not child.is_empty():
			return
		report.text += "Falha ao iniciar %s\n" % python
		failures += 1
	_lock(false)
	report.text += "Concluído." if failures == 0 else "Destinos com erro · %d" % failures


func _drain() -> void:
	for stream in ["stdio", "stderr"]:
		var pipe: FileAccess = child[stream]
		var chunk := pipe.get_buffer(65536)
		if not chunk.is_empty():
			log_bytes.append_array(chunk)
			if log_bytes.size() > 262144:
				log_bytes = log_bytes.slice(-131072)


func _process(_delta: float) -> void:
	_drain()
	if OS.is_process_running(child.pid):
		return
	_drain()
	var status := OS.get_process_exit_code(child.pid)
	child.clear()
	if status == 0 and FileAccess.file_exists(_output(current)):
		report.text += "OK · " + _output(current).get_file() + "\n"
		if FLAGS[current] == "--zip":
			for line in log_bytes.get_string_from_utf8().split("\n"):
				if line.begins_with("Física · ") or line.begins_with("APP1 · "):
					report.text += line.strip_edges() + "\n"
	else:
		failures += 1
		report.text += "Falhou · %s\n%s\n" % [TARGETS[current], log_bytes.get_string_from_utf8().right(3000)]
	_next()
