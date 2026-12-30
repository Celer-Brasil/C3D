@tool
extends Tree
## Editable target-to-source table, shared by new and existing actors.
signal changed
signal pair_selected(target: String, source: String)
var names := PackedStringArray()
var creating := true
var error := ""


func _ready() -> void:
	columns = 3
	hide_root = true
	column_titles_visible = true
	set_column_title(0,"Destino")
	set_column_title(1,"Origem")
	set_column_title(2,"↓")
	set_column_expand_ratio(1,2)
	set_column_expand(2,false)
	set_column_custom_minimum_width(2,roundi(36*EditorInterface.get_editor_scale()))
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	item_edited.connect(func(): changed.emit(); highlight())
	item_selected.connect(highlight)


func populate(source: Skeleton3D, target: Skeleton3D, config: Dictionary) -> void:
	clear()
	create_item()
	creating = target==null
	set_column_clip_content(0,true)
	set_column_clip_content(1,true)
	names = PackedStringArray(["—"])
	for i in source.get_bone_count():
		names.append(source.get_bone_name(i))
	var bones: Dictionary = config.get("bones",{})
	var down: Array = config.get("down",[])
	if target:
		for i in target.get_bone_count():
			var key := str(target.get_bone_name(i))
			_row(key,bones.get(key,key),key in down)
	else:
		for key in bones:
			_row(key,bones[key],false)


func _row(key: String, source: String, down: bool) -> TreeItem:
	var item := create_item()
	item.set_text(0,key)
	item.set_editable(0,creating)
	item.set_tooltip_text(0,"Edite o nome do novo osso." if creating else key)
	item.set_cell_mode(1,TreeItem.CELL_MODE_RANGE)
	var labels := PackedStringArray()
	for label in names:
		labels.append(label.replace(",","，").replace(":","："))
	item.set_text(1,",".join(labels))
	item.set_editable(1,true)
	item.set_range(1,maxi(0,names.find(source)))
	item.set_tooltip_text(1,"Escolha o osso correspondente no original.")
	if not creating:
		item.set_cell_mode(2,TreeItem.CELL_MODE_CHECK)
		item.set_editable(2,true)
		item.set_checked(2,down)
	item.set_tooltip_text(2,"Marque para membros que apontam para baixo no repouso do destino." if not creating else
		"O novo ator preserva a pose de repouso da origem.")
	return item


func append_bone() -> void:
	if not creating or not get_root() or get_root().get_child_count()>=24:
		return
	var used := {}
	for item in get_root().get_children():
		used[int(item.get_range(1))] = true
	for i in range(1,names.size()):
		if i not in used:
			var item := _row(names[i],names[i],false)
			item.select(1)
			scroll_to_item(item)
			changed.emit()
			return


func remove_bone() -> void:
	if creating and get_selected():
		get_selected().free()
		changed.emit()


func highlight() -> void:
	var item := get_selected()
	if item:
		pair_selected.emit(item.get_text(0),names[int(item.get_range(1))])


func profile(forward: String) -> Dictionary:
	error = ""
	var mapping := {}
	var down := []
	if not get_root() or not get_root().get_child_count():
		error = "Adicione pelo menos um osso."
		return {}
	for item in get_root().get_children():
		var key := item.get_text(0).strip_edges()
		var id := int(item.get_range(1))
		if key.is_empty() or key!=key.validate_node_name() or key in mapping:
			error = "Nome inválido ou repetido no destino – "+key
		elif id<=0:
			error = "Escolha uma origem para "+key+"."
		elif names[id] in mapping.values():
			error = "Origem repetida – "+names[id]+". Escolha outro osso."
		if error:
			item.select(1)
			scroll_to_item(item)
			return {}
		mapping[key] = names[id]
		if not creating and item.is_checked(2):
			down.append(key)
	return {"bones":mapping,"forward":forward,"down":down}
