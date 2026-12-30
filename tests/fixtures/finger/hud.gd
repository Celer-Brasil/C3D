extends CanvasLayer

var presses := 0
var releases := 0

func _ready() -> void:
	hide()
	if DisplayServer.is_touchscreen_available():
		show()

func down() -> void:
	if $Group/Jump.is_pressed() and Input.is_action_pressed(&"jump") and Input.is_action_just_pressed(&"jump"):
		presses += 1

func up() -> void:
	if not $Group/Jump.is_pressed() and not Input.is_action_pressed(&"jump") and Input.is_action_just_released(&"jump"):
		releases += 1

func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		if event.position.x < 520:
			return
		if event.pressed:
			Input.action_press("east", 0.75)
		else:
			Input.action_release("east")
		get_viewport().set_input_as_handled()
	elif event is InputEventScreenDrag:
		if event.position.x >= 520 and Input.is_action_pressed("east"):
			Input.action_press("east", 0.25)
			get_viewport().set_input_as_handled()
