extends SceneTree

const Pad = preload("gamepad.gd")


func _initialize() -> void:
	var pad := Pad.new()
	var b := InputEventJoypadButton.new()
	b.device = 0
	var ids := [JOY_BUTTON_A,JOY_BUTTON_B,JOY_BUTTON_X,JOY_BUTTON_Y,JOY_BUTTON_LEFT_SHOULDER,
		JOY_BUTTON_RIGHT_SHOULDER,JOY_BUTTON_BACK,JOY_BUTTON_START,JOY_BUTTON_LEFT_STICK,JOY_BUTTON_RIGHT_STICK]
	var bits := [1,2,4,8,16,32,256,512,2048,4096]
	for i in ids.size():
		b.button_index = ids[i]
		b.pressed = true
		assert(pad.read(b) and pad.buttons == bits[i])
		b.pressed = false
		assert(pad.read(b) and pad.buttons == 0)
	for dir in [JOY_BUTTON_DPAD_UP,JOY_BUTTON_DPAD_RIGHT]:
		b.button_index = dir
		b.pressed = true
		assert(pad.read(b))
	assert(pad.dpad == 3 and pad.buttons == 0)
	var a := InputEventJoypadMotion.new()
	a.device = 1
	a.axis = JOY_AXIS_LEFT_X
	a.axis_value = -0.5
	assert(not pad.read(a))
	pad.reset()
	assert(pad.read(a) and is_equal_approx(pad.axis.x,-64.0/127.0))
	a.axis = JOY_AXIS_TRIGGER_LEFT
	a.axis_value = 0.49
	assert(pad.read(a) and not pad.buttons)
	a.axis_value = 0.5
	assert(pad.read(a) and pad.buttons == 64)
	var errors := PackedStringArray()
	InputMap.add_action("salto")
	InputMap.add_action("tiro")
	a.device = -1
	a.axis_value = 1.0
	InputMap.action_add_event("tiro",a)
	assert(Pad.bindings(["tiro"],errors).tiro == 64 and not errors)
	InputMap.action_add_event("salto",a)
	Pad.bindings(["tiro","salto"],errors)
	assert(errors and "conflito" in errors[0])
	for id in [JOY_BUTTON_DPAD_UP,JOY_BUTTON_GUIDE]:
		b.device = -1
		b.button_index = id
		errors.clear()
		InputMap.action_erase_events("salto")
		InputMap.action_add_event("salto",b)
		Pad.bindings(["salto"],errors)
		assert(errors)
	print("OK: gamepad e InputMap")
	quit()
