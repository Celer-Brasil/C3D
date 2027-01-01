@tool
extends EditorPlugin

const RIG_STUDIO := "C3D - Esqueleto e animações"
var rig_studio: AcceptDialog

const DEVICE := "C3D - Executar na Guition S31"
const BUILD := "C3D - Compilar para CelerOS"
const BAKE := "C3D - Renderizar fundos desta sala"
const SWITCH := "C3D - Alternar sala e cenário"
const CHECK := "C3D - Verificar campanha"
const GALLERY := "C3D - Galeria de desafios"
const REHEARSE := "C3D - Ensaio de animações"
var device: AcceptDialog
var rehearsal: AcceptDialog
var gallery: AcceptDialog
var thread: Thread
var encounters: EditorNode3DGizmoPlugin
var targets: EditorNode3DGizmoPlugin
var panels: EditorNode3DGizmoPlugin
var cycles: EditorInspectorPlugin
var sounds: EditorInspectorPlugin
var platform: EditorExportPlatformExtension


func _open_rig_studio() -> void:
	if not rig_studio:
		rig_studio = preload("rig_studio.gd").new()
		EditorInterface.get_base_control().add_child(rig_studio)
	rig_studio.open_studio()


func _enter_tree() -> void:
	add_tool_menu_item(RIG_STUDIO, _open_rig_studio)
	if ProjectSettings.get_setting("c3d_fixed/s31_export",false):
		platform = preload("s31.gd").new()
		if ProjectSettings.has_setting("c3d_fixed/device_manifest"):
			device = preload("device.gd").new()
			device.busy = func(): return thread!=null
			EditorInterface.get_base_control().add_child(device)
			platform.open_device = device.open_device
			add_tool_menu_item(DEVICE,device.open_device)
		platform.ocupado = _busy
		add_export_platform(platform)
	sounds = preload("sfx_inspector.gd").new()
	add_inspector_plugin(sounds)
	cycles = preload("cycle_inspector.gd").new()
	add_inspector_plugin(cycles)
	encounters = preload("encounter_gizmo.gd").new()
	encounters.history = get_undo_redo()
	add_node_3d_gizmo_plugin(encounters)
	targets = preload("target_gizmo.gd").new()
	add_node_3d_gizmo_plugin(targets)
	panels = preload("area_gizmo.gd").new()
	add_node_3d_gizmo_plugin(panels)
	add_tool_menu_item(SWITCH, _switch)
	if ProjectSettings.has_setting("c3d_fixed/actors"):
		rehearsal = preload("rehearsal.gd").new()
		EditorInterface.get_base_control().add_child(rehearsal)
		add_tool_menu_item(REHEARSE, rehearsal.show_actors.bind(ProjectSettings.get_setting("c3d_fixed/actors")))
	if ProjectSettings.has_setting("c3d_fixed/gallery"):
		gallery = preload("gallery.gd").new()
		EditorInterface.get_base_control().add_child(gallery)
		add_tool_menu_item(GALLERY, gallery.mostrar.bind(ProjectSettings.get_setting("c3d_fixed/gallery")))
	if ProjectSettings.has_setting("c3d_fixed/check"):
		add_tool_menu_item(CHECK, _check)
	add_tool_menu_item(BAKE, _run.bind(true))
	add_tool_menu_item(BUILD, _run.bind(false))


func _busy() -> bool:
	return thread!=null or (device!=null and device.worker!=null)


func _exit_tree() -> void:
	remove_tool_menu_item(RIG_STUDIO)
	if rig_studio:
		rig_studio.queue_free()
		rig_studio = null
	if device:
		remove_tool_menu_item(DEVICE)
		platform.open_device = Callable()
		device.busy = Callable()
		device.queue_free()
	if platform:
		remove_export_platform(platform)
		platform.ocupado = Callable()
		platform = null
	remove_inspector_plugin(cycles)
	cycles = null
	remove_inspector_plugin(sounds)
	sounds = null
	remove_node_3d_gizmo_plugin(encounters)
	encounters = null
	remove_node_3d_gizmo_plugin(targets)
	remove_node_3d_gizmo_plugin(panels)
	panels = null
	targets = null
	if rehearsal:
		remove_tool_menu_item(REHEARSE)
		rehearsal.queue_free()
	if gallery:
		remove_tool_menu_item(GALLERY)
		gallery.queue_free()
	if ProjectSettings.has_setting("c3d_fixed/check"):
		remove_tool_menu_item(CHECK)
	for label in [SWITCH,BAKE,BUILD]:
		remove_tool_menu_item(label)
	if thread and thread.is_started():
		thread.wait_to_finish()


func _room() -> String:
	var scene := EditorInterface.get_edited_scene_root()
	if scene and scene.scene_file_path.get_base_dir() in ["res://salas", "res://cenarios"]:
		return scene.scene_file_path.get_file().get_basename()
	push_warning("C3D: abra uma sala ou um cenario para usar a ferramenta.")
	return ""


func _switch() -> void:
	var id := _room()
	if id:
		var dir := EditorInterface.get_edited_scene_root().scene_file_path.get_base_dir()
		var folder := "salas" if dir == "res://cenarios" else "cenarios"
		EditorInterface.open_scene_from_path("res://%s/%s.tscn" % [folder,id])


func _execute(program: String, args: PackedStringArray) -> Array:
	var output := []
	var code := OS.execute(program, args, output, true)
	if "--verificar" in args and ("ERROR:" in str(output) or "OK:" not in str(output)):
		code = 1
	return [code, output]


func _check() -> void:
	if _busy() or EditorInterface.get_unsaved_scenes().size() > 0:
		push_warning("C3D: aguarde a tarefa em andamento e salve as cenas.")
		return
	var script: String = ProjectSettings.get_setting("c3d_fixed/check")
	if not script.begins_with("res://") or not FileAccess.file_exists(script):
		push_error("C3D: indique o verificador do projeto em c3d_fixed/check")
		return
	var args := PackedStringArray(["--headless","--path",ProjectSettings.globalize_path("res://"),
		"--script",script,"--quit-after","5","--","--verificar"])
	thread = Thread.new()
	thread.start(_execute.bind(OS.get_executable_path(),args))


func _run(bake: bool) -> void:
	if _busy():
		push_warning("C3D: aguarde a tarefa em andamento.")
		return
	var id := _room() if bake else ""
	if bake and not id:
		return
	if EditorInterface.get_unsaved_scenes().size() > 0:
		push_warning("C3D: salve as cenas antes de gerar o pacote.")
		return
	var script := ProjectSettings.globalize_path(ProjectSettings.get_setting("c3d_fixed/compiler","res://ferramentas/compilar.py"))
	if not FileAccess.file_exists(script):
		push_error("C3D: abra o projeto dentro do repositorio com o compilador em " + script)
		return
	var python := OS.get_environment("C3D_PYTHON")
	if not python:
		python = "python3"
	var args := PackedStringArray([script,"--editor"])
	if ProjectSettings.get_setting("c3d_fixed/pass_executable",false):
		args.append_array(["--godot",OS.get_executable_path()])
	if bake:
		args.append_array(["--bake",id])
	print("C3D: ", "renderizando " + id if bake else "compilando", "...")
	thread = Thread.new()
	thread.start(_execute.bind(python,args))


func _process(_delta: float) -> void:
	if thread and not thread.is_alive():
		var result: Array = thread.wait_to_finish()
		thread = null
		if result[0] != 0:
			push_error("C3D: " + str(result[1]))
		else:
			print("C3D: ", str(result[1]))
			EditorInterface.get_resource_filesystem().scan()
