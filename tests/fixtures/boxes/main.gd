extends Control

var done := false
var trace := []


func record(item):
	var box = item.get_global_rect()
	trace.append(box.position.x)
	trace.append(box.position.y)
	trace.append(box.size.x)
	trace.append(box.size.y)


func sample():
	record($Panel/Margin)
	record($Panel/Margin/Body)
	record($Panel/Margin/Body/Center/Title)
	record($Panel/Margin/Body/Row)
	record($Panel/Margin/Body/Row/A)
	record($Panel/Margin/Body/Row/C)


func _ready():
	var row = $Panel/Margin/Body/Row
	var preserved = ["até", "depois"]
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	record(row.get_child(1))
	row.get_child(1).hide()
	row.get_child(0).custom_minimum_size = Vector2(410, 88)
	await get_tree().physics_frame
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	row.get_child(0).size_flags_horizontal = Control.SIZE_FILL
	row.get_child(2).size_flags_horizontal = Control.SIZE_FILL
	$Panel.size = Vector2(794, 440)
	await get_tree().process_frame
	await get_tree().process_frame
	sample()
	trace.append(preserved[1])
	done = true
