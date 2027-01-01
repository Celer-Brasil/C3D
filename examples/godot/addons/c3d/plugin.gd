@tool
extends EditorPlugin

const RIG_STUDIO := "C3D - Esqueleto e animações"
var rig_studio: AcceptDialog

var platform: EditorExportPlatformExtension
const Exporter = preload("exporter.gd")
const BUILD := "C3D - Compilar para CelerOS"
const PREVIEW := "C3D - Prévia no PC"
const DEPLOY := "C3D - Compilar, instalar e executar"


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
	add_tool_menu_item(BUILD, _export.bind(false))
	add_tool_menu_item(PREVIEW, _export.bind(true))
	add_tool_menu_item(DEPLOY, _deploy)


func _exit_tree() -> void:
	remove_tool_menu_item(RIG_STUDIO)
	if rig_studio:
		rig_studio.queue_free()
		rig_studio = null
	remove_export_platform(platform)
	platform.scene_builder = Callable()
	platform = null
	remove_tool_menu_item(BUILD)
	remove_tool_menu_item(PREVIEW)
	remove_tool_menu_item(DEPLOY)


func _build_archive(path: String, destination: String, store: bool) -> bool:
	if not ResourceLoader.exists(path,"PackedScene"):
		return false
	var monitor := Exporter.ErrorMonitor.new()
	OS.add_logger(monitor)
	var scene := ResourceLoader.load(path,"PackedScene",ResourceLoader.CACHE_MODE_IGNORE) as PackedScene
	var root := scene.instantiate() if scene else null
	OS.remove_logger(monitor)
	if not root:
		return false
	var ok := not monitor.failed and Exporter.new().build(root,false,"",0,destination,store)
	root.free()
	return ok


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
	label.text = "Guition S31 com CLRN. Substitui /sd/apps/%s e encerra o app atual.\nInforme a porta USB ou o IP pareado." % root.name
	var port := LineEdit.new()
	port.placeholder_text = "/dev/ttyACM0"
	port.text = OS.get_environment("CELER_PORT")
	fields.add_child(label)
	fields.add_child(port)
	dialog.add_child(fields)
	dialog.canceled.connect(dialog.queue_free)
	dialog.confirmed.connect(func() -> void:
		var target := port.text.strip_edges()
		dialog.queue_free()
		if target.is_empty() or not is_instance_valid(root) or root != EditorInterface.get_edited_scene_root():
			push_error("C3D: confira a cena e a porta da S31.")
			return
		Exporter.new().build(root, false, target)
	)
	EditorInterface.get_base_control().add_child(dialog)
	dialog.popup_centered()
	port.grab_focus()
