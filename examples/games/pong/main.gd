extends Node2D

## Pong: primeiro a fazer 7 pontos vence. Arraste o dedo no seu lado da tela
## para mover a raquete, ou use W e S (esquerda) e as setas (direita). P ou Esc pausa.
## No modo de 1 jogador a raquete da direita é a CPU.

const WIN_SCORE: int = 7
const CPU_SPEED: float = 430.0
const CPU_AIM: float = 34.0
const REACH: float = 57.0
const TOP: float = 52.0
const BOTTOM: float = 548.0
const LEFT_X: float = 48.0
const RIGHT_X: float = 976.0
const CENTER_Y: float = 300.0

@onready var _ball: Area2D = $Ball
@onready var _left: Area2D = $Left
@onready var _right: Area2D = $Right

var _state: int = 0
var _players: int = 1
var _score_left: int = 0
var _score_right: int = 0
var _cpu_offset: float = 0.0
var _left_index: int = -1
var _right_index: int = -1
var _left_touch: bool = false
var _right_touch: bool = false


func _process(delta: float) -> void:
	if Input.is_action_just_pressed("pause"):
		if _state == 1:
			_on_pause_pressed()
		elif _state == 2:
			_on_resume_pressed()
	if _state != 1:
		return
	if delta > 0.04:
		delta = 0.04
	if _right.cpu:
		_run_cpu(delta)


func _input(event: InputEvent) -> void:
	# Arrastar o dedo: a metade esquerda manda na raquete esquerda, a direita na direita.
	if _state != 1:
		return
	if event is InputEventScreenTouch:
		if not event.pressed:
			if event.index == _left_index:
				_left_touch = false
				_left.touch_y = -1.0
			if event.index == _right_index:
				_right_touch = false
				_right.touch_y = -1.0
			return
		# O botão Pausa fica no topo, no centro: um toque ali não move raquete nenhuma.
		if event.position.y < 90.0 and event.position.x > 440.0 and event.position.x < 584.0:
			return
		if event.position.x < 512.0:
			_left_touch = true
			_left_index = event.index
			_left.touch_y = event.position.y
		elif _players == 2:
			_right_touch = true
			_right_index = event.index
			_right.touch_y = event.position.y
	elif event is InputEventScreenDrag:
		if event.index == _left_index and _left_touch:
			_left.touch_y = event.position.y
		elif event.index == _right_index and _right_touch:
			_right.touch_y = event.position.y


func _run_cpu(delta: float) -> void:
	# Segue a bola com velocidade máxima limitada quando ela vem na direção da CPU.
	# Senão volta ao centro. O desvio _cpu_offset faz a CPU mirar fora do centro.
	var target: float = CENTER_Y
	if _ball.direction.x > 0.0:
		target = _ball.position.y + _cpu_offset
	var dy: float = target - _right.position.y
	if dy < 4.0 and dy > -4.0:
		dy = 0.0
	var step: float = CPU_SPEED * delta
	if dy > step:
		dy = step
	elif dy < -step:
		dy = -step
	_right.position.y = clamp(_right.position.y + dy, TOP, BOTTOM)


func _bounce(area: Area2D, paddle: Area2D, dir: int) -> void:
	if area.name != "Ball":
		return
	# O ângulo de saída depende do ponto da raquete que a bola acertou.
	var offset: float = clamp((area.position.y - paddle.position.y) / REACH, -1.0, 1.0)
	area.direction = Vector2(float(dir), offset * 1.1).normalized()
	area.boost()
	_cpu_offset = randf_range(-CPU_AIM, CPU_AIM)


func _point(side: int) -> void:
	if side == 0:
		_score_left += 1
		$Hud/LeftScore.text = str(_score_left)
	else:
		_score_right += 1
		$Hud/RightScore.text = str(_score_right)
	if _score_left >= WIN_SCORE or _score_right >= WIN_SCORE:
		_finish(side)
		return
	# Quem sofreu o ponto recebe o saque.
	if side == 0:
		_ball.reset(1)
	else:
		_ball.reset(-1)
	_cpu_offset = randf_range(-CPU_AIM, CPU_AIM)


func _finish(side: int) -> void:
	_state = 3
	_ball.frozen = true
	_ball.position = Vector2(512.0, CENTER_Y)
	_left.frozen = true
	_right.frozen = true
	_drop_touches()
	var heading: String = "Jogador 1 venceu!"
	if _players == 1:
		if side == 0:
			heading = "Você venceu!"
		else:
			heading = "A CPU venceu"
	elif side == 1:
		heading = "Jogador 2 venceu!"
	$Over/Heading.text = heading
	$Over/Detail.text = "%d x %d" % [_score_left, _score_right]
	$Over/Resume.visible = false
	$Over/Again.visible = true
	$Hud.visible = false
	$Over.visible = true


func _drop_touches() -> void:
	_left_touch = false
	_right_touch = false
	_left.touch_y = -1.0
	_right.touch_y = -1.0


func _on_one_player_pressed() -> void:
	_start(1)


func _on_two_players_pressed() -> void:
	_start(2)


func _on_again_pressed() -> void:
	_start(_players)


func _on_pause_pressed() -> void:
	if _state != 1:
		return
	_state = 2
	_ball.frozen = true
	_left.frozen = true
	_right.frozen = true
	_drop_touches()
	$Over/Heading.text = "Pausado"
	$Over/Detail.text = "A bola espera onde parou."
	$Over/Again.visible = false
	$Over/Resume.visible = true
	$Hud.visible = false
	$Over.visible = true


func _on_resume_pressed() -> void:
	if _state != 2:
		return
	_state = 1
	_ball.frozen = false
	_left.frozen = false
	_right.frozen = false
	$Over.visible = false
	$Hud.visible = true


func _on_menu_pressed() -> void:
	_state = 0
	_ball.frozen = true
	_left.frozen = true
	_right.frozen = true
	_ball.position = Vector2(512.0, CENTER_Y)
	_left.position = Vector2(LEFT_X, CENTER_Y)
	_right.position = Vector2(RIGHT_X, CENTER_Y)
	_drop_touches()
	$Over.visible = false
	$Hud.visible = false
	$Start.visible = true


func _start(players: int) -> void:
	_players = players
	_state = 1
	_score_left = 0
	_score_right = 0
	$Hud/LeftScore.text = "0"
	$Hud/RightScore.text = "0"
	_left.position = Vector2(LEFT_X, CENTER_Y)
	_right.position = Vector2(RIGHT_X, CENTER_Y)
	_left.solo = players == 1
	_right.cpu = players == 1
	_cpu_offset = 0.0
	_drop_touches()
	_left.frozen = false
	_right.frozen = false
	_ball.frozen = false
	_ball.reset(randi_range(0, 1) * 2 - 1)
	$Start.visible = false
	$Over.visible = false
	$Hud.visible = true
	$Hud/PauseBtn.visible = true


func _on_left_entered(area: Area2D) -> void:
	_bounce(area, _left, 1)


func _on_right_entered(area: Area2D) -> void:
	_bounce(area, _right, -1)


func _on_left_wall_entered(area: Area2D) -> void:
	if area.name == "Ball":
		_point(1)


func _on_right_wall_entered(area: Area2D) -> void:
	if area.name == "Ball":
		_point(0)


func _on_ceiling_entered(area: Area2D) -> void:
	if area.name == "Ball" and area.direction.y < 0.0:
		area.direction = Vector2(area.direction.x, -area.direction.y)


func _on_floor_entered(area: Area2D) -> void:
	if area.name == "Ball" and area.direction.y > 0.0:
		area.direction = Vector2(area.direction.x, -area.direction.y)
