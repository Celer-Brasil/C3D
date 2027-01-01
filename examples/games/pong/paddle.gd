extends Area2D

## Raquete do Pong. No teclado usa as ações left_move_up/down e right_move_up/down
## da demonstração original. No toque, a cena raiz informa a altura do dedo em
## touch_y; -1 significa "sem dedo". Com cpu = true quem manda é a cena raiz.

const MOVE_SPEED: float = 560.0
const TOP: float = 52.0
const BOTTOM: float = 548.0

var touch_y: float = -1.0
var solo: bool = false
var cpu: bool = false
var frozen: bool = false
var _up: String = ""
var _down: String = ""


func _ready() -> void:
	var n := String(name).to_lower()
	_up = n + "_move_up"
	_down = n + "_move_down"


func _process(delta: float) -> void:
	if frozen or cpu:
		return
	if touch_y >= 0.0:
		position.y = clamp(touch_y, TOP, BOTTOM)
		return
	# Move up and down based on input.
	var input: float = Input.get_action_strength(_down) - Input.get_action_strength(_up)
	if solo:
		input += Input.get_action_strength("right_move_down") - Input.get_action_strength("right_move_up")
		if input > 1.0:
			input = 1.0
		elif input < -1.0:
			input = -1.0
	position.y = clamp(position.y + input * MOVE_SPEED * delta, TOP, BOTTOM)
