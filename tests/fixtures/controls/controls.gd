extends Node2D

var trace := []

func _ready():
	trace.append(InputMap.has_action("jump"))
	trace.append(InputMap.action_get_deadzone("jump"))

func _input(event):
	if event.is_action_pressed("jump"):
		trace.append("pressed")
		get_viewport().set_input_as_handled()
	if event.is_action_released("jump"):
		trace.append("released")
	if event is InputEventKey:
		trace.append(event.physical_keycode == KEY_SPACE)
	if event is InputEventJoypadButton:
		trace.append(event.button_index == JOY_BUTTON_A)
	if event is InputEventMouseButton:
		trace.append(Input.is_action_pressed("fire"))

func _unhandled_input(event):
	if event.is_action_pressed("jump"):
		trace.append("unhandled")
	if event.is_action_released("jump"):
		trace.append("up")

func _process(_delta):
	if Input.is_action_just_pressed("jump"):
		trace.append("start")
	if Input.is_action_just_released("jump"):
		trace.append("end")
	if Input.is_action_pressed("jump"):
		$Result.text = "Jump"
	else:
		$Result.text = "Stand"

func axes():
	var direction = Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
	trace.append(int(direction.x * 100))
	trace.append(int(direction.y * 100))
	trace.append(int(Input.get_axis("ui_left", "ui_right") * 100))

func manual():
	Input.action_press("ui_right")
	Input.action_press("ui_down")
	axes()
	Input.action_release("ui_right")
	Input.action_release("ui_down")
	axes()
