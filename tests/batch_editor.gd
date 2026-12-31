@tool
extends EditorPlugin

func _enter_tree() -> void:
	if OS.has_environment("C3D_BATCH_TEST"):
		run.call_deferred()

func run() -> void:
	var out := OS.get_environment("C3D_BATCH_TEST")
	OS.unset_environment("C3D_BATCH_TEST")
	for frame in 35:
		await get_tree().process_frame
	var plugin
	for item in get_tree().root.find_children("*", "EditorPlugin", true, false):
		if item.has_method("_open_batch"):
			plugin = item
			break
	assert(plugin)
	plugin._open_batch()
	var ui = plugin.batch
	await get_tree().process_frame
	assert(ui.visible and ui.targets.size() == 4)
	var stage := OS.get_environment("C3D_BATCH_PROFILE")
	if stage == "geometry":
		var current: Dictionary = ui._profile()
		assert(current.get("triangle_budget") == 12000 and current.get("raster_triangles") == 4600)
		assert(ui.settings.raster.editable)
		assert(not current.has("wheel_visual_contact"))
		ui.settings.wheel_fit.button_pressed = true
		ui.settings.nodes.value = 650
		ui.settings.custom_buffer.button_pressed = false
		assert(not ui.settings.raster.editable and not ui._profile().has("raster_triangles"))
		ui.settings.custom_buffer.button_pressed = true
		ui.settings.triangles.value = 11000
		ui.save.pressed.emit()
		var restored: Dictionary = ui.settings.read_options()
		assert(restored.get("triangle_budget") == 11000 and restored.get("raster_triangles") == 4600)
		assert(restored.get("wheel_visual_contact") == true and ui.settings.wheel_fit.button_pressed)
		assert(restored.get("nodes") == 650 and ui.settings.nodes.value == 650)
		print("GEOMETRY OK")
		ui.hide()
		get_tree().quit()
		return
	var compact := OS.has_environment("C3D_BATCH_COMPACT")
	var bullet_kib := int(OS.get_environment("C3D_BATCH_COMPACT")) if compact else 1152
	if stage in ["save", "restore"] and ui.settings.sd_assets.button_pressed != OS.has_environment("C3D_BATCH_SD"):
		push_error("Opção de recursos no microSD não restaurada")
		get_tree().quit(1)
		return
	if compact:
		var options: Dictionary = ui._profile()
		if not ui.settings.compact.button_pressed or options.get("instances") != 3 or not options.get("recycle", false):
			push_error("Opções de memória e de instâncias não restauradas")
			get_tree().quit(1)
			return
	if stage == "save":
		ui.native_app.button_pressed = true
		if not compact:
			ui.touch.text = "move_left,move_right:turn_left,turn_right,launch"
		ui.renderer.select(1)
		ui.settings.nodes.value = 556 if compact else 160
		ui.settings.bullet.value = bullet_kib
		ui.settings.fast.button_pressed = true
		ui.settings.profile.button_pressed = true
		ui.paths.button_pressed = true
		ui.settings.paths.C3D_ROOT.text = OS.get_environment("TEST_C3D_ROOT")
		ui.settings.paths.GDNC.text = OS.get_environment("TEST_GDNC")
		ui.save.pressed.emit()
		print("PROFILE ", ui.report.text)
		ui.hide()
		await get_tree().create_timer(2.0).timeout
		get_tree().quit()
		return
	if stage == "restore":
		if not ui.native_app.button_pressed or ui.settings.bullet.value != (bullet_kib) or ui.settings.nodes.value != (556 if compact else 160) or ui.settings.path("C3D_ROOT").is_empty():
			push_error("Perfil não restaurado: " + ui.report.text)
			get_tree().quit(1)
			return
		assert(ui.settings.fast.button_pressed and ui.settings.profile.button_pressed)
		assert(ui.renderer.selected == 1 and ("move_forward+jump" if compact else "launch") in ui.touch.text)
		ui.picker.dir_selected.emit(out)
		ui.export_button.pressed.emit()
		while not ui.child.is_empty():
			await get_tree().process_frame
		print("PROFILE REPORT ", ui.report.text)
		if ui.failures or ui.report.text.count("OK ·") != 4 or "bloco contínuo" not in ui.report.text:
			get_tree().quit(1)
			return
		if DisplayServer.get_name() != "headless":
			for frame in 5:
				await get_tree().process_frame
			ui.get_texture().get_image().save_png(out.path_join("editor.png"))
		ui.hide()
		await get_tree().process_frame
		print("BATCH OK")
		get_tree().quit()
		return
	ui.folder.text = ProjectSettings.globalize_path("res://")
	ui.export_button.pressed.emit()
	assert(ui.child.is_empty() and "fora do projeto" in ui.report.text)
	ui.picker.dir_selected.emit(out)
	ui.targets[0].button_pressed = false
	assert(ui.native_app.disabled and ui.native_physics.disabled and ui.touch.editable)
	ui.targets[3].button_pressed = false
	assert(ui.native_app.disabled and ui.native_physics.disabled and not ui.touch.editable)
	ui.targets[3].button_pressed = true
	ui.targets[0].button_pressed = true
	assert(not ui.native_physics.disabled and ui.touch.editable)
	assert(not ui.native_app.disabled and not ui.native_app.button_pressed)
	ui.native_app.button_pressed = true
	assert(ui.native_physics.disabled)
	ui.native_app.button_pressed = false
	assert(not ui.native_physics.disabled)
	var dynamics := OS.has_environment("C3D_BATCH_DYNAMICS")
	var native_app := OS.has_environment("C3D_BATCH_APP")
	if native_app or dynamics:
		if native_app:
			ui.native_app.button_pressed = true
			ui.touch.text = "move_left,move_right:turn_left,turn_right,launch"
		assert(not ui.native_physics.button_pressed)
		for i in range(1, ui.targets.size()):
			ui.targets[i].button_pressed = false
	elif OS.has_environment("C3D_BATCH_PHYSICS"):
		ui.native_physics.button_pressed = true
		assert(ui.native_app.disabled)
		ui.touch.text = "move_left,move_right:jump"
	ui.renderer.select(1)
	ui.export_button.pressed.emit()
	assert(not ui.child.is_empty() and ui.export_button.disabled)
	assert(ui.native_app.disabled and ui.native_physics.disabled and not ui.touch.editable)
	while not ui.child.is_empty():
		await get_tree().process_frame
	print("BATCH REPORT ", ui.report.text)
	if ui.failures != 0 or ui.report.text.count("OK ·") != (1 if dynamics or native_app else 4):
		get_tree().quit(1)
		return
	if DisplayServer.get_name() != "headless":
		for frame in 5:
			ui.report.queue_redraw()
			await get_tree().process_frame
		ui.get_texture().get_image().save_png(out.path_join("editor.png"))
	ui.export_button.pressed.emit()
	if not ui.child.is_empty() or not ui.overwrite.visible:
		push_error("Diálogo de substituição ausente")
		get_tree().quit(1)
		return
	ui.overwrite.hide()
	ui.hide()
	print("BATCH OK")
	get_tree().quit()
