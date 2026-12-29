@tool
extends EditorProperty
## O Inspetor registra o vetor completo no historico, inclusive ao inserir e remover.
var rows := VBoxContainer.new()
var add := Button.new()
var fields: Array = []


func _init() -> void:
	var panel := VBoxContainer.new()
	add_child(panel)
	set_bottom_editor(panel)
	panel.add_child(rows)
	add.text = "+ Trecho"
	add.pressed.connect(_insert.bind(-1))
	panel.add_child(add)


func _values() -> Array[Vector2i]:
	return get_edited_object().get(get_edited_property()).duplicate()


func _insert(index: int) -> void:
	var tones := _values()
	if tones.size() >= 24:
		return
	if index < 0:
		tones.append(Vector2i(440,60))
	else:
		tones.insert(index+1,tones[index])
	emit_changed(get_edited_property(),tones)


func _remove(index: int) -> void:
	var tones := _values()
	tones.remove_at(index)
	emit_changed(get_edited_property(),tones)


func _change(value: float, index: int, axis: int) -> void:
	var tones := _values()
	if index < tones.size() and tones[index][axis] != roundi(value):
		tones[index][axis] = roundi(value)
		emit_changed(get_edited_property(),tones)


func _row(index: int) -> void:
	var row := HBoxContainer.new()
	rows.add_child(row)
	var cells := []
	for axis in 2:
		var field := EditorSpinSlider.new()
		field.suffix = "Hz" if axis==0 else "ms"
		field.tooltip_text = "Frequência de 20 a 20000 Hz ou 0 para pausa" if axis==0 else "Duração de 1 a 1000 ms"
		field.min_value = 0 if axis==0 else 1
		field.max_value = 20000 if axis==0 else 1000
		field.step = 1
		field.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		field.value_changed.connect(_change.bind(index,axis))
		row.add_child(field)
		cells.append(field)
	for duplicate in [true,false]:
		var button := Button.new()
		button.flat = true
		button.icon = get_theme_icon("Duplicate" if duplicate else "Remove","EditorIcons")
		button.tooltip_text = "Duplicar trecho" if duplicate else "Excluir trecho"
		button.pressed.connect(_insert.bind(index) if duplicate else _remove.bind(index))
		row.add_child(button)
		cells.append(button)
	fields.append(cells)


func _update_property() -> void:
	var tones := _values()
	while fields.size() > tones.size():
		fields.pop_back()
		var row := rows.get_child(-1)
		rows.remove_child(row)
		row.queue_free()
	while fields.size() < tones.size():
		_row(fields.size())
	add.disabled = tones.size() >= 24 or is_read_only()
	for i in tones.size():
		for axis in 2:
			fields[i][axis].set_value_no_signal(tones[i][axis])
			fields[i][axis].read_only = is_read_only()
		fields[i][2].disabled = add.disabled
		fields[i][3].disabled = is_read_only() or tones.size()==1
