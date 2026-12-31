extends CanvasLayer

var presses := 0
var releases := 0
var jumps := 0
var stops := 0
var actions := 0
var propagated := 0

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
	# A drag while the finger is held is not a second action event.
	if event.is_action_pressed(&"jump") and event.is_pressed() and not event.is_echo():
		jumps += 1
	if event.is_action_released(&"jump") and event.get_action_strength(&"jump") == 0.0:
		stops += 1
	if event is InputEventAction:
		if event.action == &"shoot" and event.is_action(&"shoot") and event.strength == 1.0:
			actions += 1
			if event.pressed:
				get_viewport().set_input_as_handled()
	elif event is InputEventScreenTouch:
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

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventAction:
		propagated += 1
