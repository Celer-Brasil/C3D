@tool
extends RefCounted
## Canal de gamepad do CelerOS (API 61). A mesma mascara alimenta a previa e o ES5.
const BUTTONS := {
	JOY_BUTTON_A:1, JOY_BUTTON_B:2, JOY_BUTTON_X:4, JOY_BUTTON_Y:8,
	JOY_BUTTON_LEFT_SHOULDER:16, JOY_BUTTON_RIGHT_SHOULDER:32,
	JOY_BUTTON_BACK:256, JOY_BUTTON_START:512,
	JOY_BUTTON_LEFT_STICK:2048, JOY_BUTTON_RIGHT_STICK:4096
}
const TRIGGERS := {JOY_AXIS_TRIGGER_LEFT:64,JOY_AXIS_TRIGGER_RIGHT:128}
const DIRECTIONS := {JOY_BUTTON_DPAD_UP:1,JOY_BUTTON_DPAD_RIGHT:2,JOY_BUTTON_DPAD_DOWN:4,JOY_BUTTON_DPAD_LEFT:8}
var device := -1
var buttons := 0
var dpad := 0
var axis := Vector2.ZERO


## Os direcionais e o analogico esquerdo ficam reservados para navegacao.
static func bindings(actions: Array, errors: PackedStringArray) -> Dictionary:
	var result := {}
	var used := {}
	for action in actions:
		var mask := 0
		if not InputMap.has_action(action):
			errors.append("InputMap: falta "+action)
			continue
		for event in InputMap.action_get_events(action):
			var bit := 0
			if event is InputEventKey:
				continue
			if event is InputEventJoypadButton:
				bit = BUTTONS.get(event.button_index,0)
			elif event is InputEventJoypadMotion and event.axis_value > 0:
				bit = TRIGGERS.get(event.axis,0)
			if not bit or event.device >= 0:
				errors.append("InputMap: "+action+" requer botao ou gatilho positivo de qualquer controle: "+event.as_text())
			elif used.has(bit) and used[bit] != action:
				errors.append("InputMap: conflito entre "+used[bit]+" e "+action)
			else:
				used[bit] = action
				mask |= bit
		if not mask:
			errors.append("InputMap: falta botao para "+action)
		result[action] = mask
	return result


func reset() -> void:
	device = -1
	buttons = 0
	dpad = 0
	axis = Vector2.ZERO


func read(event: InputEvent) -> bool:
	if not (event is InputEventJoypadButton or event is InputEventJoypadMotion):
		return false
	if device != -1 and event.device != device:
		if buttons or dpad or axis.length_squared() > 0.04:
			return false
		if event is InputEventJoypadMotion and absf(event.axis_value) < 0.25:
			return false
		reset()
	device = event.device
	var bit := 0
	var pressed := false
	if event is InputEventJoypadButton:
		pressed = event.pressed
		if event.button_index in DIRECTIONS:
			bit = DIRECTIONS[event.button_index]
			dpad = dpad | bit if pressed else dpad & ~bit
			return true
		bit = BUTTONS.get(event.button_index,0)
	elif event.axis in TRIGGERS:
		bit = TRIGGERS[event.axis]
		pressed = event.axis_value >= 0.5
	elif event.axis == JOY_AXIS_LEFT_X or event.axis == JOY_AXIS_LEFT_Y:
		axis[event.axis] = roundf(clampf(event.axis_value,-1,1)*127)/127
		return true
	if not bit:
		return false
	buttons = buttons | bit if pressed else buttons & ~bit
	return true
