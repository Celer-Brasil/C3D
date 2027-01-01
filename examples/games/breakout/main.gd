extends Control

## Breakout: port do Breakout do CelerOS (CelerOS-OpenApps/apps/Breakout) para a
## Guition S31. Arraste a raquete, quebre os tijolos e avance de nível. A colisão
## é feita aqui mesmo, por retângulos e com subpassos: a bola nunca atravessa a
## raquete nem um tijolo entre dois quadros. No teclado, as setas (ou A e D) movem,
## espaço lança e P ou Esc pausa.

const COLS: int = 8
const ROWS: int = 5
const BRICKS: int = 40
const BRICK_PITCH_X: int = 70
const BRICK_PITCH_Y: int = 34
const BRICK_W: int = 66
const BRICK_H: int = 28
const BRICK_X: int = 12
const BRICK_Y: int = 20
const COURT_W: float = 584.0
const COURT_H: float = 524.0
const COURT_SCREEN_X: float = 36.0
const WALL: float = 2.0
const BALL_R: float = 8.0
const PADDLE_W: float = 120.0
const PADDLE_H: float = 18.0
const PADDLE_Y: float = 480.0
const PADDLE_START_X: float = 232.0
const PADDLE_MARGIN: float = 6.0
const KEY_SPEED: float = 560.0
const BASE_SPEED: float = 290.0
const LEVEL_SPEED: float = 44.0
const SUBSTEP: float = 6.0
const MAX_SUBSTEPS: int = 12
const START_LIVES: int = 3
const MAX_LIVES: int = 5
const LIFE_EVERY: int = 500
const LEVEL_BONUS: int = 100
const FLASH_TIME: float = 0.3
const LEVEL_FLASH_TIME: float = 0.4
const TOUCH_TOP: float = 300.0
const RECORD_PATH: String = "user://record.json"

# estados da partida
const MENU: int = 0
const PLAYING: int = 1
const PAUSED: int = 2
const OVER: int = 3
const HELP: int = 4

@onready var _ball: ColorRect = $Field/Court/Ball
@onready var _paddle: ColorRect = $Field/Court/Paddle

# pool fixo: os 40 tijolos e as 5 bolinhas de vida já existem na cena
var _bricks: Array = []
var _alive: Array = []
var _lives_full: Array = []
var _state: int = MENU
var _serving: bool = true
var _score: int = 0
var _best: int = 0
var _best_base: int = 0
var _record_dirty: bool = false
var _new_record: bool = false
var _level: int = 1
var _lives: int = START_LIVES
var _lives_shown: int = -1
var _next_life: int = LIFE_EVERY
var _speed: float = BASE_SPEED
var _paddle_x: float = PADDLE_START_X
var _ball_x: float = 0.0
var _ball_y: float = 0.0
var _vx: float = 0.0
var _vy: float = 0.0
var _touch_index: int = -1
var _paddle_px: int = -1
var _ball_px: int = -1
var _ball_py: int = -1
var _flash_left: float = 0.0
var _level_flash_left: float = 0.0


func _ready() -> void:
	_bricks = $Field/Court/Bricks.get_children()
	for i in range(BRICKS):
		_alive.append(true)
	_lives_full = $Game/Lives/Full.get_children()
	var data: Variant = _load_record()
	if data is Dictionary and data.get("best") is float:
		_best = int(data.get("best"))
	_show_menu()


func _process(delta: float) -> void:
	if Input.is_action_just_pressed("pause"):
		if _state == PLAYING:
			_on_pause_pressed()
		elif _state == PAUSED:
			_on_resume_pressed()
	if _state == PLAYING:
		_tick_play(delta)
	elif _state == OVER:
		_place_sprites()
		_tick_flashes(delta)


func _input(event: InputEvent) -> void:
	# Um toque que começa na metade de baixo da tela manda na raquete; ao soltar,
	# lança a bola. Só um toque por vez, como no Pong.
	if _state != PLAYING:
		return
	if event is InputEventScreenTouch:
		if event.pressed:
			if event.position.y < TOUCH_TOP:
				return
			_touch_index = event.index
			_follow(event.position.x - COURT_SCREEN_X)
		elif event.index == _touch_index:
			_touch_index = -1
			if _serving:
				_launch()
	elif event is InputEventScreenDrag:
		if event.index == _touch_index:
			_follow(event.position.x - COURT_SCREEN_X)


# ------------------------------------------------------------------ simulação ---
func _tick_play(delta: float) -> void:
	# Como no original: o passo fica entre 1 ms e 50 ms.
	if delta > 0.05:
		delta = 0.05
	if delta < 0.001:
		delta = 0.001
	_move_by_keys(delta)
	_step_physics(delta)
	_place_sprites()
	_tick_flashes(delta)


func _move_by_keys(delta: float) -> void:
	var dir: int = 0
	if Input.is_action_pressed("move_left"):
		dir -= 1
	if Input.is_action_pressed("move_right"):
		dir += 1
	if dir != 0:
		_follow(_paddle_x + PADDLE_W * 0.5 + float(dir) * KEY_SPEED * delta)
	if _serving and Input.is_action_just_pressed("launch"):
		_launch()


# A raquete vai para o x do dedo (centro da raquete no dedo), presa nas paredes.
func _follow(center_x: float) -> void:
	_paddle_x = clamp(center_x - PADDLE_W * 0.5, PADDLE_MARGIN, COURT_W - PADDLE_W - PADDLE_MARGIN)
	if _serving:
		_ball_x = _paddle_x + PADDLE_W * 0.5


# Só mexe nos nós quando o pixel muda: o APP1 redesenha a união do que mudou.
func _place_sprites() -> void:
	var px: int = int(round(_paddle_x))
	if px != _paddle_px:
		_paddle_px = px
		_paddle.position = Vector2(float(px), PADDLE_Y)
	var bx: int = int(round(_ball_x - BALL_R))
	var by: int = int(round(_ball_y - BALL_R))
	if bx != _ball_px or by != _ball_py:
		_ball_px = bx
		_ball_py = by
		_ball.position = Vector2(float(bx), float(by))


# A bola anda em subpassos curtos e confere paredes, raquete, tijolos e fundo
# em cada um deles, então nunca atravessa nada entre dois quadros.
func _step_physics(delta: float) -> void:
	if _serving:
		return
	var dist: float = _speed * delta
	# Subpassos de no máximo SUBSTEP px, de 1 a MAX_SUBSTEPS por quadro.
	var n: int = int(dist / SUBSTEP) + 1
	n = clamp(n, 1, MAX_SUBSTEPS)
	var sdt: float = delta / float(n)
	for s in range(n):
		_ball_x += _vx * _speed * sdt
		_ball_y += _vy * _speed * sdt
		_bounce_walls()
		if _vy > 0.0:
			_bounce_paddle()
		if _hit_bricks():
			if _level_cleared():
				_next_level()
				return
		# fundo do campo: perde vida
		if _ball_y - BALL_R > COURT_H + 8.0:
			_lose_life()
			return


func _bounce_walls() -> void:
	if _ball_x < WALL + BALL_R:
		_ball_x = WALL + BALL_R
		if _vx < 0.0:
			_vx = -_vx
	if _ball_x > COURT_W - WALL - BALL_R:
		_ball_x = COURT_W - WALL - BALL_R
		if _vx > 0.0:
			_vx = -_vx
	if _ball_y < WALL + BALL_R:
		_ball_y = WALL + BALL_R
		if _vy < 0.0:
			_vy = -_vy


# Só quando a bola desce: o ângulo de saída depende de onde bateu na raquete.
func _bounce_paddle() -> void:
	if _ball_y + BALL_R < PADDLE_Y or _ball_y - BALL_R > PADDLE_Y + PADDLE_H:
		return
	if _ball_x + BALL_R < _paddle_x or _ball_x - BALL_R > _paddle_x + PADDLE_W:
		return
	_ball_y = PADDLE_Y - BALL_R
	var rel: float = (_ball_x - (_paddle_x + PADDLE_W * 0.5)) / (PADDLE_W * 0.5)
	rel = clamp(rel, -1.0, 1.0)
	var ang: float = rel * 1.05
	_vx = sin(ang)
	_vy = -cos(ang)


# Um tijolo por subpasso; reflete pelo eixo da menor penetração, como no original.
func _hit_bricks() -> bool:
	for i in range(BRICKS):
		if not _alive[i]:
			continue
		var bx: float = float(BRICK_X + (i % COLS) * BRICK_PITCH_X)
		var by: float = float(BRICK_Y + int(i / COLS) * BRICK_PITCH_Y)
		if _ball_x + BALL_R <= bx or _ball_x - BALL_R >= bx + float(BRICK_W):
			continue
		if _ball_y + BALL_R <= by or _ball_y - BALL_R >= by + float(BRICK_H):
			continue
		var ox: float = _fmin(_ball_x + BALL_R, bx + float(BRICK_W)) - _fmax(_ball_x - BALL_R, bx)
		var oy: float = _fmin(_ball_y + BALL_R, by + float(BRICK_H)) - _fmax(_ball_y - BALL_R, by)
		if ox < oy:
			if _ball_x < bx + float(BRICK_W) * 0.5:
				_ball_x = bx - BALL_R
			else:
				_ball_x = bx + float(BRICK_W) + BALL_R
			_vx = -_vx
		else:
			if _ball_y < by + float(BRICK_H) * 0.5:
				_ball_y = by - BALL_R
			else:
				_ball_y = by + float(BRICK_H) + BALL_R
			_vy = -_vy
		_break_brick(i)
		return true
	return false


func _fmin(a: float, b: float) -> float:
	if b < a:
		return b
	return a


func _fmax(a: float, b: float) -> float:
	if b > a:
		return b
	return a


func _break_brick(index: int) -> void:
	_alive[index] = false
	var brick: ColorRect = _bricks[index]
	brick.visible = false
	# Pontos por fileira, de cima para baixo: 50, 40, 30, 20, 10.
	_add_score((ROWS - int(index / COLS)) * 10)


func _level_cleared() -> bool:
	for alive: bool in _alive:
		if alive:
			return false
	return true


# Campo limpo: nível seguinte com os tijolos de novo e a bola mais rápida.
func _next_level() -> void:
	_level += 1
	_speed += LEVEL_SPEED
	_add_score(LEVEL_BONUS)
	_level_flash_left = LEVEL_FLASH_TIME
	$Field/Court/LevelFlash.visible = true
	_build_bricks()
	_reset_ball()


func _build_bricks() -> void:
	for i in range(BRICKS):
		_alive[i] = true
		_bricks[i].visible = true


func _add_score(points: int) -> void:
	_score += points
	if _score > _best:
		_best = _score
		_record_dirty = true
	# Vida extra a cada LIFE_EVERY pontos, até MAX_LIVES.
	while _score >= _next_life and _lives < MAX_LIVES:
		_next_life += LIFE_EVERY
		_lives += 1
	_update_hud()


func _lose_life() -> void:
	_lives -= 1
	_flash_left = FLASH_TIME
	$Field/Court/Flash.visible = true
	if _lives <= 0:
		_finish()
	else:
		_reset_ball()
	_update_hud()


func _finish() -> void:
	_state = OVER
	_touch_index = -1
	_new_record = _score > _best_base and _score > 0
	_reset_ball()
	$Game/ServeHint.visible = false
	$Game/PauseBtn.visible = false
	_save_record()
	$Reveal.start()


func _reset_ball() -> void:
	_serving = true
	_ball_x = _paddle_x + PADDLE_W * 0.5
	_ball_y = PADDLE_Y - BALL_R - 1.0
	_vx = 0.0
	_vy = 0.0
	$Game/ServeHint.visible = true


func _launch() -> void:
	if not _serving or _state != PLAYING:
		return
	var ang: float = (randf() * 2.0 - 1.0) * 0.9
	# Nunca quase reto para cima: o saque sai ao menos um pouco de lado.
	if ang > -0.25 and ang < 0.25:
		if randf() < 0.5:
			ang = -0.3
		else:
			ang = 0.3
	_vx = sin(ang)
	_vy = -cos(ang)
	_serving = false
	$Game/ServeHint.visible = false


func _tick_flashes(delta: float) -> void:
	if _flash_left > 0.0:
		_flash_left -= delta
		if _flash_left <= 0.0:
			$Field/Court/Flash.visible = false
	if _level_flash_left > 0.0:
		_level_flash_left -= delta
		if _level_flash_left <= 0.0:
			$Field/Court/LevelFlash.visible = false


func _hide_flashes() -> void:
	_flash_left = 0.0
	_level_flash_left = 0.0
	$Field/Court/Flash.visible = false
	$Field/Court/LevelFlash.visible = false


# ----------------------------------------------------------------------- HUD ---
func _best_text() -> String:
	if _best > 0:
		return str(_best)
	return "--"


func _set_text(label: Label, text: String) -> void:
	if label.text != text:
		label.text = text


# Os rótulos só mudam quando o valor muda, para o redesenho parcial ficar barato.
func _update_hud() -> void:
	_set_text($Game/Score, str(_score))
	_set_text($Game/Best, _best_text())
	_set_text($Game/Level, str(_level))
	_set_text($Menu/Best, _best_text())
	if _lives != _lives_shown:
		_lives_shown = _lives
		for i in range(MAX_LIVES):
			var dot: Panel = _lives_full[i]
			dot.visible = i < _lives


# -------------------------------------------------------------------- telas ----
func _show_menu() -> void:
	_state = MENU
	_touch_index = -1
	$Reveal.stop()
	_save_record()
	_paddle_x = PADDLE_START_X
	_build_bricks()
	_reset_ball()
	$Game/ServeHint.visible = false
	_hide_flashes()
	_place_sprites()
	_update_hud()
	$Menu.visible = true
	$Game.visible = false
	$Help.visible = false
	$Pause.visible = false
	$Result.visible = false


func _start_game() -> void:
	_state = PLAYING
	_touch_index = -1
	_score = 0
	_lives = START_LIVES
	_level = 1
	_speed = BASE_SPEED
	_next_life = LIFE_EVERY
	_best_base = _best
	_new_record = false
	$Reveal.stop()
	_paddle_x = PADDLE_START_X
	_build_bricks()
	_reset_ball()
	_hide_flashes()
	_place_sprites()
	_update_hud()
	$Menu.visible = false
	$Help.visible = false
	$Pause.visible = false
	$Result.visible = false
	$Game.visible = true
	$Game/PauseBtn.visible = true


func _on_play_pressed() -> void:
	_start_game()


func _on_again_pressed() -> void:
	_start_game()


func _on_menu_pressed() -> void:
	_show_menu()


func _on_howto_pressed() -> void:
	_state = HELP
	$Help.visible = true


func _on_back_pressed() -> void:
	_show_menu()


func _on_pause_pressed() -> void:
	if _state != PLAYING:
		return
	_state = PAUSED
	_touch_index = -1
	$Game/ServeHint.visible = false
	$Pause.visible = true


func _on_resume_pressed() -> void:
	if _state != PAUSED:
		return
	_state = PLAYING
	$Pause.visible = false
	$Game/ServeHint.visible = _serving


func _on_reveal_timeout() -> void:
	if _state != OVER:
		return
	$Result/Heading.text = "Fim de jogo"
	if _new_record:
		$Result/Heading.text = "Novo recorde!"
	$Result/Detail.text = "Pontos %d · Recorde %d" % [_score, _best]
	$Result.visible = true


# ------------------------------------------------------------------ recorde ---
func _load_record() -> Variant:
	if not FileAccess.file_exists(RECORD_PATH):
		return null
	var file: FileAccess = FileAccess.open(RECORD_PATH, FileAccess.READ)
	if FileAccess.get_open_error() != OK:
		return null
	var json: JSON = JSON.new()
	if json.parse(file.get_as_text()) != OK:
		return null
	return json.get_data()


# Grava só quando o recorde mudou (no fim da partida e ao voltar ao menu), e não
# a cada tijolo: no aparelho, escrever no arquivo a cada ponto daria engasgos.
func _save_record() -> void:
	if not _record_dirty:
		return
	var file: FileAccess = FileAccess.open(RECORD_PATH, FileAccess.WRITE)
	if FileAccess.get_open_error() == OK:
		file.store_string(JSON.stringify({"best": _best}))
		_record_dirty = false


# ------------------------------------------------------------------ capturas ---
# Os três métodos seguintes só servem para o examples/shots.gd tirar capturas.

# Lança a bola num ângulo fixo, para a captura ser sempre a mesma.
func _demo_launch() -> void:
	if _state != PLAYING:
		return
	_serving = false
	_vx = 0.35
	_vy = -0.937
	$Game/ServeHint.visible = false


# Quebra n tijolos da fileira de baixo, do centro para fora.
func _demo_quebra(count: int) -> void:
	if _state != PLAYING:
		return
	var order: Array = [19, 20, 18, 21, 17, 22, 16, 23]
	for i in range(mini(count, order.size())):
		if _alive[order[i]]:
			_break_brick(order[i])


# Derruba a bola até acabarem as vidas: serve para capturar a tela de fim.
func _demo_fim() -> void:
	if _state != PLAYING:
		return
	var left: int = _lives
	for i in range(left):
		_serving = false
		_ball_y = COURT_H + 40.0
		_lose_life()
