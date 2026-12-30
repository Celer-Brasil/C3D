extends Control
var trace := []

func down():
	trace.append("down")
	trace.append($Key.is_pressed())

func up():
	trace.append("up")
	trace.append($Key.is_pressed())

func action():
	trace.append("action")
	trace.append($Key.button_pressed)

func toggled_state(value):
	trace.append(value)

func _ready():
	$Key.pressed.connect(action)
	$Key.toggled.connect(toggled_state)

func sample():
	trace.append($Key.is_pressed())
	trace.append($Key.button_pressed)
	trace.append($Key.get_draw_mode())
	trace.append($Key.is_hovered())
