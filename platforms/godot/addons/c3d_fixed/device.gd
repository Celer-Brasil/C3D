@tool
extends AcceptDialog
## A descoberta so ocorre com o painel aberto. Compilar e comparar nao instalam.
var targets := OptionButton.new()
var port := LineEdit.new()
var refresh := Button.new()
var storage := Button.new()
var check: Button
var install: Button
var status := Label.new()
var destination := Label.new()
var scene := Label.new()
var scene_path := ""
var progress := ProgressBar.new()
var worker: Thread
var action_id := ""
var started := 0
var last_second := -1
var progress_path := ""
var busy: Callable


func _ready() -> void:
	title = "C3D  /  Guition S31"
	get_ok_button().text = "Fechar"
	var scale_factor := EditorInterface.get_editor_scale()
	var body := VBoxContainer.new()
	add_child(body)
	body.add_theme_constant_override("separation",roundi(10*EditorInterface.get_editor_scale()))
	body.add_child(destination)
	scene.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	scene.custom_minimum_size.x = 452*scale_factor
	body.add_child(scene)
	var bar := HBoxContainer.new()
	body.add_child(bar)
	bar.add_child(targets)
	targets.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	targets.item_selected.connect(_select)
	refresh.text = "Buscar placas"
	bar.add_child(refresh)
	refresh.pressed.connect(_start.bind("--devices"))
	storage.text = "Testar microSD"
	storage.tooltip_text = "Grava, relê e apaga dois arquivos temporários. Não abre nem fecha o jogo."
	bar.add_child(storage)
	storage.pressed.connect(_start.bind("--sd-check"))
	port.placeholder_text = "Porta USB ou IP pareado"
	port.text_changed.connect(func(_value): _buttons())
	body.add_child(port)
	var hint := Label.new()
	hint.text = "Conferir compara os arquivos sem fechar o jogo.\nInstalar substitui a pasta no microSD e encerra o app atual."
	body.add_child(hint)
	check = add_button("Conferir instalação",true,"verify")
	install = add_button("Instalar e abrir",true,"deploy")
	custom_action.connect(func(action):
		if action=="verify":
			_start("--verify-device")
		elif action=="deploy":
			_start("--deploy")
	)
	progress.indeterminate = true
	progress.custom_minimum_size.y = 5
	progress.show_percentage = false
	body.add_child(progress)
	status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status.custom_minimum_size = Vector2(488,48)*scale_factor
	status.size = status.custom_minimum_size
	status.max_lines_visible = 3
	body.add_child(status)
	_buttons()
	set_process(false)


func open_device(preview := false) -> Error:
	if worker and preview != (scene_path != ""):
		push_warning("C3D: aguarde o fim da operação atual.")
		return ERR_BUSY
	if not worker:
		var path: String = ProjectSettings.get_setting("c3d_fixed/device_manifest","")
		var app = JSON.parse_string(FileAccess.get_file_as_string(path))
		if not app is Dictionary or not app.get("name") or not app.get("version"):
			push_error("C3D: confira o manifesto do aplicativo.")
			return ERR_INVALID_DATA
		var name_on_disk: String = app.name
		var current := ""
		if preview:
			var config: String = ProjectSettings.get_setting("c3d_fixed/device_preview","")
			var spec = JSON.parse_string(FileAccess.get_file_as_string(config))
			if not spec is Dictionary or not spec.get("name") or not spec.get("scenes") is Array or str(spec.name).nocasecmp_to(app.name)==0 or spec.get("packageName")==app.get("packageName"):
				push_error("C3D: configure um pacote de ensaio separado.")
				return ERR_INVALID_DATA
			var root := EditorInterface.get_edited_scene_root()
			current = root.scene_file_path if root else ""
			if current.get_extension()!="tscn" or (not current in spec.scenes and not current.get_base_dir() in spec.scenes):
				push_warning("C3D: abra e salve uma cena de ensaio em " + ", ".join(spec.scenes))
				return ERR_INVALID_PARAMETER
			name_on_disk = spec.name
		scene_path = current
		scene.visible = preview
		scene.text = "Ensaio sem gravação  ·  " + scene_path
		install.text = "Instalar e ensaiar" if preview else "Instalar e abrir"
		destination.text = "%s  %s    ·    /sd/apps/%s" % [name_on_disk,app.version,name_on_disk]
		_start("--devices")
	popup_centered_clamped(Vector2i(Vector2(556,280)*EditorInterface.get_editor_scale()))
	return OK


func _select(index: int) -> void:
	port.visible = index == 0
	port.text = OS.get_environment("CELER_PORT") if index == 0 else targets.get_item_metadata(index)
	_buttons()


func _buttons() -> void:
	refresh.disabled = worker!=null
	targets.disabled = worker!=null
	port.editable = worker==null and targets.selected<=0
	check.disabled = worker!=null or port.text.strip_edges().is_empty()
	install.disabled = check.disabled
	storage.disabled = check.disabled
	progress.visible = worker!=null
	get_ok_button().text = "Ocultar" if worker else "Fechar"


func _execute(command: String, args: PackedStringArray) -> Array:
	var output := []
	var code := OS.execute(command,args,output,true)
	return [code,"\n".join(output).strip_edges()]


func _start(action: String) -> void:
	if worker or (busy.is_valid() and busy.call()):
		status.text = "Aguarde a tarefa em andamento."
		return
	var compiling := action=="--verify-device" or action=="--deploy"
	if action!="--devices" and (port.text.strip_edges().is_empty() or (compiling and EditorInterface.get_unsaved_scenes().size()>0)):
		status.text = "Salve as cenas e escolha a placa antes de continuar."
		return
	if compiling and scene_path:
		var root := EditorInterface.get_edited_scene_root()
		if not root or root.scene_file_path != scene_path:
			status.text = "A cena mudou. Reabra o ensaio na cena desejada."
			return
	action_id = action
	var python := OS.get_environment("C3D_PYTHON")
	var compiler := ProjectSettings.globalize_path(ProjectSettings.get_setting("c3d_fixed/compiler",""))
	var args := PackedStringArray([compiler,"--editor","--godot",OS.get_executable_path(),action])
	if action=="--devices":
		targets.clear()
		targets.add_item("Informar porta ou IP")
		_select(0)
		status.text = "Buscando S31 por USB e Wi-Fi"
	else:
		progress_path = EditorInterface.get_editor_paths().get_cache_dir().path_join("c3d-%d-%d.txt" % [OS.get_process_id(),Time.get_ticks_usec()])
		args.append_array([port.text.strip_edges(),"--device-status",progress_path])
		if compiling and scene_path:
			args.append_array(["--scene",scene_path])
		status.text = "Preparando a compilação" if compiling else "Testando gravação no microSD"
	started = Time.get_ticks_msec()
	last_second = -1
	worker = Thread.new()
	if worker.start(_execute.bind(python if python else "python3",args))!=OK:
		worker = null
		status.text = "Não foi possível iniciar o processo."
	_buttons()
	set_process(worker!=null)


func _process(_delta: float) -> void:
	if not worker:
		return
	if worker.is_alive():
		var elapsed := int((Time.get_ticks_msec()-started)/1000.0)
		if elapsed!=last_second and progress_path and FileAccess.file_exists(progress_path):
			last_second = elapsed
			var stage := FileAccess.get_file_as_string(progress_path).strip_edges()
			if stage:
				status.text = "%s  ·  %d s" % [stage,elapsed]
		return
	var result: Array = worker.wait_to_finish()
	worker = null
	set_process(false)
	_clear_status()
	var log: String = result[1]
	if result[0]!=0:
		status.text = log.get_slice("\n",log.get_slice_count("\n")-1).trim_prefix("ValueError: ").right(240) if log else "Confira C3D_PYTHON e o caminho do compilador."
		push_error("C3D: "+status.text)
	elif action_id=="--devices":
		var found = JSON.parse_string(log)
		if found is Array:
			for address in found:
				targets.add_item("Guition S31   ·   "+str(address))
				targets.set_item_metadata(targets.item_count-1,address)
			if found.size()==1:
				targets.select(1)
				_select(1)
				status.text = "Uma S31 encontrada."
			elif found:
				status.text = "Escolha o destino."
			else:
				status.text = "Nenhuma S31 encontrada. Confira o cabo ou o pareamento."
		else:
			status.text = "Resposta de descoberta inválida."
	elif "C3D S31 OK: " in log:
		status.text = log.get_slice("C3D S31 OK: ",1)
		print("C3D: ",status.text)
	else:
		status.text = "Sem confirmação do celerctl. Confira a instalação."
		push_error("C3D: "+status.text)
	_buttons()


func _clear_status() -> void:
	if progress_path and FileAccess.file_exists(progress_path):
		DirAccess.remove_absolute(progress_path)
	progress_path = ""


func _exit_tree() -> void:
	if worker:
		worker.wait_to_finish()
		worker = null
	_clear_status()
