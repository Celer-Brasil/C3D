@tool
extends EditorExportPlatformExtension
## Destino C3D para o dialogo Exportar e para a CLI do Godot.
## Cada projeto fornece o compilador que entende as suas cenas.
var logo: Texture2D
var ocupado: Callable
var scene_builder: Callable
var open_device: Callable


func _get_name() -> String:
	return "CelerOS S31"


func _get_os_name() -> String:
	return "CelerOS"


func _get_logo() -> Texture2D:
	if not logo:
		var img := Image.new()
		img.load_svg_from_string('<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><rect fill="#123444" x="1" y="4" width="30" height="24" rx="5"/><path fill="none" stroke="#62dfce" stroke-width="3" d="M23 10H14L8 16L14 22H23"/><circle cx="21" cy="16" r="3" fill="#ffbd62"/></svg>')
		logo = ImageTexture.create_from_image(img)
	return logo


func _get_options_count() -> int:
	if not open_device.is_valid():
		return 0
	return 2 if ProjectSettings.has_setting("c3d_fixed/device_preview") else 1


func _get_options_tooltip() -> String:
	return "Executar na Guition S31"


func _get_option_label(device: int) -> String:
	if device == 1:
		return "Guition S31  ·  Ensaiar cena atual"
	return "Guition S31  ·  USB ou Wi-Fi"


func _get_option_tooltip(device: int) -> String:
	if device == 1:
		return "Abrir a cena salva em um aplicativo separado no microSD"
	return "Escolher a placa, conferir ou instalar o aplicativo no microSD"


func _get_device_architecture(_device: int) -> String:
	return "riscv32"


func _get_run_icon() -> Texture2D:
	return _get_logo()


func _get_option_icon(_device: int) -> Texture2D:
	return _get_logo()


func _run(_preset: EditorExportPreset, device: int, _debug_flags: int) -> Error:
	if device < 0 or device >= _get_options_count():
		return ERR_UNAVAILABLE
	return open_device.call(true) if device == 1 else open_device.call()


func _get_export_options() -> Array[Dictionary]:
	var options: Array[Dictionary] = [{"name":"c3d/compress_zip","type":TYPE_BOOL,"default_value":true}]
	options.append({"name":"architectures/riscv32","type":TYPE_BOOL,"default_value":true,"usage":PROPERTY_USAGE_STORAGE})
	if scene_builder.is_valid():
		options.append({"name":"c3d/native_app","type":TYPE_BOOL,"default_value":false})
		options.append({"name":"c3d/scene","type":TYPE_STRING,"hint":PROPERTY_HINT_FILE,"hint_string":"*.tscn","default_value":""})
	elif ProjectSettings.has_setting("c3d_fixed/device_preview"):
		options.append({"name":"c3d/preview_scene","type":TYPE_STRING,"hint":PROPERTY_HINT_FILE,"hint_string":"*.tscn","default_value":""})
	return options


func _get_binary_extensions(_preset: EditorExportPreset) -> PackedStringArray:
	return PackedStringArray(["zip"])


func _get_platform_features() -> PackedStringArray:
	return PackedStringArray(["celeros","esp32s31","guition-s31"])


func _get_preset_features(_preset: EditorExportPreset) -> PackedStringArray:
	return PackedStringArray()


func _compiler() -> String:
	return ProjectSettings.globalize_path(ProjectSettings.get_setting("c3d_fixed/compiler",""))


func _has_valid_export_configuration(_preset: EditorExportPreset, _debug: bool) -> bool:
	set_config_missing_templates(false)
	var ok := scene_builder.is_valid() or FileAccess.file_exists(_compiler())
	set_config_error("" if ok else "C3D: configure c3d_fixed/compiler no projeto.")
	return ok


func _has_valid_project_configuration(_preset: EditorExportPreset) -> bool:
	return FileAccess.file_exists("res://project.godot")


func _export_project(preset: EditorExportPreset, debug: bool, path: String, _flags: int) -> Error:
	if (ocupado.is_valid() and ocupado.call()) or EditorInterface.get_unsaved_scenes().size()>0:
		add_message(EXPORT_MESSAGE_ERROR,"C3D","Salve as cenas e aguarde o fim da compilacao anterior.")
		return ERR_BUSY
	if path.get_extension().to_lower()!="zip":
		add_message(EXPORT_MESSAGE_ERROR,"C3D","Escolha um destino .zip para o pacote da S31.")
		return ERR_INVALID_PARAMETER
	var destino := path if path.is_absolute_path() else "res://".path_join(path)
	destino = ProjectSettings.globalize_path(destino).simplify_path()
	if scene_builder.is_valid():
		var scene := str(preset.get("c3d/scene"))
		if scene.is_empty():
			scene = ProjectSettings.get_setting("application/run/main_scene","")
		if scene_builder.call(scene,destino,preset.get("c3d/compress_zip")==false,preset.get("c3d/native_app")==true):
			return OK
		add_message(EXPORT_MESSAGE_ERROR,"C3D","Confira a cena inicial e a saida do compilador.")
		return ERR_CANT_CREATE
	var python := OS.get_environment("C3D_PYTHON")
	var args := PackedStringArray([_compiler(),"--editor","--godot",OS.get_executable_path(),"--s31-zip",destino])
	if ProjectSettings.has_setting("c3d_fixed/device_preview"):
		var preview = preset.get("c3d/preview_scene")
		if preview:
			if not debug:
				add_message(EXPORT_MESSAGE_ERROR,"C3D","Use depuração para o ensaio ou limpe Preview Scene para exportar o jogo.")
				return ERR_INVALID_PARAMETER
			args.append_array(["--scene",str(preview)])
	if preset.get("c3d/compress_zip")==false:
		args.append("--store-zip")
	var saida := []
	var code := OS.execute(python if python else "python3",args,saida,true)
	var log := "\n".join(saida)
	if code!=0 or "C3D ZIP OK" not in log or not FileAccess.file_exists(destino):
		add_message(EXPORT_MESSAGE_ERROR,"C3D","Confira C3D_PYTHON, Node e as cenas.\n"+log.right(3000))
		printerr(log)
		return ERR_CANT_CREATE
	print(log)
	return OK
