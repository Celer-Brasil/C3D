extends Control

var trace := []
var done := false

func record(value):
	trace.append(value)

func read_box(item):
	var box = item.get_rect()
	record(box.position.x)
	record(box.position.y)
	record(box.size.x)
	record(box.size.y)

func _ready():
	var first = $Grid/First
	first.toggled.connect(record)
	first.button_pressed = true
	first.set_pressed_no_signal(false)
	record(first.is_pressed())
	first.set_pressed(true)
	first.set_disabled(true)
	record(first.is_disabled())
	$Slider.value_changed.connect(record)
	$Slider.value = 4.6
	$Slider.set_value(50)
	$Slider.set_value_no_signal(-2)
	record($Slider.get_value())
	await get_tree().process_frame
	await get_tree().process_frame
	read_box(first)
	read_box($Grid/Second)
	read_box($Grid/Third)
	var area = first.get_global_rect()
	record(area.has_point(Vector2(25,36)))
	record(area.has_point(area.end))
	record(area.get_center().x)
	record(area.get_area())
	$Grid.hide()
	record(first.is_visible_in_tree())
	record(first.is_visible())
	$Grid.show()
	$Grid.columns = 3
	$Grid.queue_sort()
	await get_tree().process_frame
	await get_tree().process_frame
	read_box(first)
	read_box($Grid/Third)
	var added = Button.new()
	added.custom_minimum_size = Vector2(110,52)
	added.set_text("D")
	$Grid.add_child(added)
	$Grid/Second.hide()
	await get_tree().process_frame
	await get_tree().process_frame
	read_box($Grid/Third)
	read_box(added)
	record(added.get_text())
	record(added.get_global_position().x)
	record(added.get_size().y)
	$Grid.remove_child(added)
	record(added.is_visible_in_tree())
	added.queue_free()
	done = true
