@tool
extends EditorPlugin

const RIG_STUDIO := "C3D - Esqueleto e animações"
var rig_studio: AcceptDialog

var platform: EditorExportPlatformExtension
const Exporter = preload("exporter.gd")
const CHECK := "C3D - Verificar compatibilidade"
const BUILD := "C3D - Compilar para CelerOS"
const PREVIEW := "C3D - Prévia no PC"
const DEPLOY := "C3D - Compilar, instalar e executar"
const BATCH := "C3D - Exportar para PC, Android e CelerOS"
var batch: AcceptDialog
# Busca da S31 ao alcance para o dialogo de deploy, fora da thread do editor.
var detector: Thread


func _open_batch() -> void:
	if not batch:
		batch = preload("batch_export.gd").new()
		EditorInterface.get_base_control().add_child(batch)
	batch.call("open")


func _open_rig_studio() -> void:
	if not rig_studio:
		# A exportação headless também carrega o plugin sem as ferramentas de rig.
		var path := get_script().resource_path.get_base_dir().path_join("rig_studio.gd") as String
		if not ResourceLoader.exists(path):
			push_error("C3D: ferramenta de esqueleto ausente em " + path)
			return
		var studio := load(path) as GDScript
		if not studio or not studio.can_instantiate():
			return
		rig_studio = studio.new()
		EditorInterface.get_base_control().add_child(rig_studio)
	rig_studio.open_studio()


func _enter_tree() -> void:
	add_tool_menu_item(RIG_STUDIO, _open_rig_studio)
	platform = preload("s31.gd").new()
	platform.scene_builder = _build_archive
	add_export_platform(platform)
	add_tool_menu_item(CHECK, _check)
	add_tool_menu_item(BUILD, _export.bind(false))
	add_tool_menu_item(PREVIEW, _export.bind(true))
	add_tool_menu_item(DEPLOY, _deploy)
	add_tool_menu_item(BATCH, _open_batch)


func _exit_tree() -> void:
	remove_tool_menu_item(RIG_STUDIO)
	if rig_studio:
		rig_studio.queue_free()
		rig_studio = null
	remove_export_platform(platform)
	platform.scene_builder = Callable()
	platform = null
	remove_tool_menu_item(CHECK)
	remove_tool_menu_item(BUILD)
	remove_tool_menu_item(PREVIEW)
	remove_tool_menu_item(DEPLOY)
	remove_tool_menu_item(BATCH)
	if batch:
		batch.queue_free()
		batch = null
	if detector and detector.is_started():
		detector.wait_to_finish()
		detector = null


func _build_archive(path: String, destination: String, store: bool, native_app := false) -> bool:
	if not ResourceLoader.exists(path,"PackedScene"):
		return false
	var monitor := Exporter.ErrorMonitor.new()
	OS.add_logger(monitor)
	var scene := ResourceLoader.load(path,"PackedScene",ResourceLoader.CACHE_MODE_IGNORE) as PackedScene
	var root := scene.instantiate() if scene else null
	OS.remove_logger(monitor)
	if not root:
		return false
	var ok := not monitor.failed and Exporter.new().build(root,false,"",0,destination,store,false,native_app)
	root.free()
	return ok


func _check() -> void:
	var root := EditorInterface.get_edited_scene_root()
	if not root:
		push_error("C3D: abra uma cena primeiro.")
		return
	var exporter := Exporter.new()
	var ok := exporter.build(root, false, "", 0, "", false, true)
	var dialog := AcceptDialog.new()
	# Perdas na S31 nao impedem exportar, mas precisam aparecer junto do resultado.
	var losses := exporter.warnings.size()
	dialog.title = "C3D  ·  " + ("Conversão validada" if ok else "Falha na conversão") + ("  ·  %d perdas na S31" % losses if losses else "")
	var details := TextEdit.new()
	details.editable = false
	details.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	details.text = exporter.report if exporter.report else "\n".join(exporter.errors)
	if details.text.is_empty():
		details.text = "Consulte a saída do Godot."
	dialog.add_child(details)
	dialog.close_requested.connect(dialog.queue_free)
	dialog.confirmed.connect(dialog.queue_free)
	EditorInterface.get_base_control().add_child(dialog)
	dialog.popup_centered_clamped(Vector2i(740, 340))


func _export(preview: bool) -> void:
	var root := EditorInterface.get_edited_scene_root()
	if root == null:
		push_error("C3D: abra uma cena primeiro.")
		return
	var exporter := Exporter.new()
	if not exporter.build(root, preview) or not preview:
		return
	var frame := Image.load_from_file(exporter.preview_path)
	if not frame:
		push_error("C3D: falha ao carregar a previa.")
		return
	var dialog := AcceptDialog.new()
	dialog.title = "C3D - " + str(root.name)
	var view := TextureRect.new()
	view.texture = ImageTexture.create_from_image(frame)
	view.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	view.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	dialog.add_child(view)
	dialog.close_requested.connect(dialog.queue_free)
	dialog.confirmed.connect(dialog.queue_free)
	EditorInterface.get_base_control().add_child(dialog)
	dialog.popup_centered_clamped(Vector2i(1056, 680))


func _deploy() -> void:
	var root := EditorInterface.get_edited_scene_root()
	if not root:
		push_error("C3D: abra uma cena primeiro.")
		return
	var dialog := ConfirmationDialog.new()
	dialog.title = DEPLOY
	dialog.ok_button_text = "Instalar e executar"
	var fields := VBoxContainer.new()
	var label := Label.new()
	var app := Exporter.app_name(root, Exporter.uses_app1(Exporter.project_options()))
	label.text = "Guition S31. Substitui /sd/apps/%s e encerra o app atual.\nInforme a porta USB ou o IP pareado." % app
	var port := LineEdit.new()
	port.placeholder_text = "/dev/ttyACM0 ou IP pareado"
	port.text = OS.get_environment("CELER_PORT")
	if port.text.is_empty():
		# Preencher com a unica S31 ao alcance, sem travar o editor esperando o celerctl.
		detector = Thread.new()
		detector.start(Exporter.detect_devices)
		_fill_port.call_deferred(port, dialog)
	fields.add_child(label)
	fields.add_child(port)
	dialog.add_child(fields)
	dialog.canceled.connect(dialog.queue_free)
	dialog.confirmed.connect(func() -> void:
		var target := port.text.strip_edges()
		dialog.queue_free()
		if target.is_empty() or not is_instance_valid(root) or root != EditorInterface.get_edited_scene_root() or app != Exporter.app_name(root, Exporter.uses_app1(Exporter.project_options())):
			push_error("C3D: confira a cena e a porta da S31.")
			return
		Exporter.new().build(root, false, target)
	)
	EditorInterface.get_base_control().add_child(dialog)
	dialog.popup_centered()
	port.grab_focus()


func _fill_port(port: LineEdit, dialog: ConfirmationDialog) -> void:
	while detector and detector.is_alive():
		# O celerctl responde em poucos segundos; consultar de novo no proximo quadro.
		await get_tree().process_frame
		if not is_instance_valid(dialog):
			return
	var ports: PackedStringArray = detector.wait_to_finish() if detector else PackedStringArray()
	detector = null
	# So a placa unica. Com varias, ou com o campo ja preenchido a mao, nao escolher por ele.
	if is_instance_valid(port) and port.text.is_empty() and ports.size() == 1:
		port.text = ports[0]
