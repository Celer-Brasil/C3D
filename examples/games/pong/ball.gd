extends Area2D

## Bola do Pong: acelera com o tempo, como na demonstração original, e espera
## um instante antes de cada saque. A cena raiz decide a direção do saque.

const START_SPEED: float = 320.0
const RAMP: float = 10.0
const HIT_BOOST: float = 16.0
const MAX_SPEED: float = 700.0
const SERVE_WAIT: float = 0.8

var direction := Vector2.LEFT
var frozen: bool = false
var _speed: float = START_SPEED
var _wait: float = 0.0

@onready var _initial_pos := position


func _process(delta: float) -> void:
	if frozen:
		return
	if _wait > 0.0:
		_wait -= delta
		return
	if delta > 0.04:
		delta = 0.04
	_speed += delta * RAMP
	if _speed > MAX_SPEED:
		_speed = MAX_SPEED
	position += _speed * delta * direction


func reset(serve: int) -> void:
	direction = Vector2(float(serve), randf_range(-0.5, 0.5)).normalized()
	position = _initial_pos
	_speed = START_SPEED
	_wait = SERVE_WAIT


func boost() -> void:
	_speed += HIT_BOOST
	if _speed > MAX_SPEED:
		_speed = MAX_SPEED
