@tool
extends EditorPlugin


func _enter_tree() -> void:
	if not OS.has_environment("RIG_ZIP"):
		return
	run.call_deferred()


func run() -> void:
	for i in 12:
		await get_tree().process_frame
	var plugin
	for item in get_tree().root.find_children("*","EditorPlugin",true,false):
		if item.has_method("_open_rig_studio"):
			plugin = item
			break
	print("RIGTEST plugin ",plugin)
	assert(plugin)
	plugin._open_rig_studio()
	var ui = plugin.rig_studio
	await get_tree().process_frame
	ui._pick("source")
	assert(ui.picker.visible and ui.picker.file_mode==FileDialog.FILE_MODE_OPEN_FILE)
	ui.picker.hide()
	ui.picker.file_selected.emit(OS.get_environment("RIG_ZIP"))
	print("RIGTEST ",ui.status.text," ",ui.stats.text," ",ui.clips.item_count)
	assert(ui.valid and ui.clip and ui.clips.item_count>=100)
	ui.fit.button_pressed = false
	assert(not ui.valid and ui.save_actor.disabled)
	ui.update.pressed.emit()
	assert(not ui.valid and "limite" in ui.status.text)
	ui.fit.button_pressed = true
	ui.update.pressed.emit()
	assert(ui.valid and ui.clip)
	ui.search.text = "Sprint_Shield_Loop"
	ui.search.text_changed.emit(ui.search.text)
	ui.clips.select(0)
	ui.clips.item_selected.emit(0)
	ui.play.pressed.emit()
	assert(ui.running)
	var start = ui.elapsed
	await get_tree().process_frame
	await get_tree().process_frame
	assert(ui.elapsed!=start)
	ui.play.pressed.emit()
	ui.scrub.value = 0.2
	assert(not ui.running)
	ui._step(1)
	assert(absf(ui.elapsed-4.0/15)<0.001)
	ui._step(-1)
	ui.bones.button_pressed = true
	ui.mapping.get_root().get_child(2).select(1)
	await capture(ui,"simplificar")
	ui.save_actor.pressed.emit()
	assert(ui.picker.visible and ui.picker.current_dir=="res://")
	ui.picker.hide()
	ui.picker.file_selected.emit("res://novo.tscn")
	assert(ui._save("res://corrida.tres","clip"))
	assert(ui._save("res://mapa.json","map"))
	var saved = load("res://novo.tscn").instantiate()
	assert(saved.get_node("Esqueleto/Modelo").mesh)
	assert(saved.get_node("AnimationPlayer").has_animation("Sprint_Shield_Loop"))
	saved.free()
	var first = ui.mapping.get_root().get_child(0)
	first.set_range(1,ui.mapping.get_root().get_child(1).get_range(1))
	ui.mapping.item_edited.emit()
	assert(not ui.clip and not ui.valid and ui.save_clip.disabled)
	ui.update.pressed.emit()
	assert("repetida" in ui.status.text)
	ui.load_profile("res://mapa.json")
	assert(ui.valid and ui.clip)
	ui.mapping.get_root().get_child(2).select(0)
	ui.remove_bone.pressed.emit()
	assert(ui.mapping.get_root().get_child_count()==15)
	ui.add_bone.pressed.emit()
	assert(ui.mapping.get_root().get_child_count()==16)
	if ui.targets.item_count==1:
		ui._add_target("res://novo.tscn")
	ui.targets.select(1)
	ui.targets.item_selected.emit(1)
	print("RIGTEST target ",ui.status.text," ",ui.stats.text)
	assert(ui.valid and ui.clip)
	ui.search.text = "Walk"
	ui.search.text_changed.emit("Walk")
	for i in ui.clips.item_count:
		if ui.clips.get_item_text(i)=="Walk_Fwd_Loop":
			ui.clips.select(i)
			ui.clips.item_selected.emit(i)
	ui.bones.button_pressed = false
	ui.scrub.value = 0.31
	await capture(ui,"dalva")
	assert(ui._save("res://passo.tres","clip"))
	assert(ui.save_actor.disabled)
	ui.loop.button_pressed = false
	ui.fps.value = 30
	assert(ui.clip.loop_mode==Animation.LOOP_NONE and is_equal_approx(ui.clip.step,1.0/30))
	ui.scrub.value = ui.scrub.max_value-0.001
	ui.play.pressed.emit()
	await get_tree().process_frame
	await get_tree().process_frame
	assert(not ui.running)
	ui.hide()
	assert(not ui.source.actor and not ui.result.actor)
	plugin._open_rig_studio()
	assert(ui.save_actor.disabled and ui.save_clip.disabled and ui.clips.item_count==0)
	ui.hide()
	print("RIGTEST OK")


func capture(ui, label: String) -> void:
	for i in 5:
		ui.source.refresh()
		ui.result.refresh()
		await get_tree().process_frame
	if DisplayServer.get_name()!="headless" and OS.has_environment("RIG_CAPTURE"):
		print("RIGTEST capture ",label," ",ui.size," ",ui.get_texture().get_image().save_png(ProjectSettings.globalize_path("res://../"+label+".png")))

