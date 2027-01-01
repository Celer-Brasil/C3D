extends Control

## Snake Godot: port do snake.gd de MCMLXXXV (CC0) para a Guition S31.
## A cobra só vira à esquerda ou à direita e dá a volta nas bordas do tabuleiro.
## Toque nas setas da coluna direita. No teclado, setas ou A e D viram; P pausa.

const COLS: int = 25
const ROWS: int = 14
const CELL: int = 32
const START_LENGTH: int = 5
const SPAWN_MARGIN: int = 5
const POOL: int = 80
const BASE_STEP: float = 0.2
const STEP_DELTA: float = 0.02
const SPEED_LEVELS: int = 6
const POINTS_PER_FOOD: int = 5
const POINTS_PER_SPEEDUP: int = 25
const RECORD_PATH: String = "user://record.json"

@onready var _food_sprite: Sprite2D = $Frame/Board/Grid/Food
var _pool: Array = []
var _heads: Array = []
var _cells: Array = []
var _food: Vector2i = Vector2i(0, 0)
var _dir: int = 0
var _head_shown: int = -1
var _can_turn: bool = true
var _state: int = 0
var _paused: bool = false
var _score: int = 0
var _speed: int = 0
var _best: int = 0


func _ready() -> void:
	_pool = $Frame/Board/Grid/Body.get_children()
	_heads = [$Frame/Board/Grid/HeadRight, $Frame/Board/Grid/HeadDown, $Frame/Board/Grid/HeadLeft, $Frame/Board/Grid/HeadUp]
	var data: Variant = _load_record()
	if data is Dictionary and data.get("best") is float:
		_best = int(data.get("best"))
	_show_title()


func _process(_delta: float) -> void:
	# Só leitura de entrada: nada na tela muda dentro do _process.
	if Input.is_action_just_pressed("pause"):
		if _paused:
			_on_resume_pressed()
		else:
			_on_pause_pressed()
	if Input.is_action_just_pressed("turn_left"):
		_turn(-1)
	elif Input.is_action_just_pressed("turn_right"):
		_turn(1)


func _dir_vector(index: int) -> Vector2i:
	if index == 0:
		return Vector2i(1, 0)
	elif index == 1:
		return Vector2i(0, 1)
	elif index == 2:
		return Vector2i(-1, 0)
	return Vector2i(0, -1)


func _pos(cell: Vector2i) -> Vector2:
	return Vector2(float(cell.x * CELL), float(cell.y * CELL))


func _turn(side: int) -> void:
	if _state == 0 or _state == 3 or _paused or not _can_turn:
		return
	# Um vira por passo: o jogador não pode fazer a cobra voltar sobre o corpo.
	_dir = wrapi(_dir + side, 0, 4)
	_can_turn = false
	_place_head()


func _place_head() -> void:
	if _head_shown >= 0 and _head_shown != _dir:
		_heads[_head_shown].visible = false
	_head_shown = _dir
	var head: Sprite2D = _heads[_dir]
	head.position = _pos(_cells[_cells.size() - 1])
	head.visible = true


func _hits_body(cell: Vector2i) -> bool:
	# A cauda (primeiro elemento) sai da casa no mesmo passo; a cabeça é o último.
	for i in range(1, _cells.size() - 1):
		if _cells[i] == cell:
			return true
	return false


func _occupied(cell: Vector2i) -> bool:
	for other: Vector2i in _cells:
		if other == cell:
			return true
	return false


func _step() -> void:
	var count: int = _cells.size()
	var head: Vector2i = _cells[count - 1]
	var vector: Vector2i = _dir_vector(_dir)
	var next: Vector2i = Vector2i(wrapi(head.x + vector.x, 0, COLS), wrapi(head.y + vector.y, 0, ROWS))
	if _hits_body(next):
		_finish()
		return
	# Com o pool cheio a cobra ainda come e pontua, mas para de crescer.
	var eats: bool = next == _food
	var grows: bool = eats and count - 1 < POOL
	if grows:
		# Cresce: o corpo ganha a casa que era da cabeça.
		var added: Sprite2D = _pool[count - 1]
		added.position = _pos(head)
		added.visible = true
		_cells.append(next)
	else:
		# A cauda vira o pescoço: só dois sprites mudam de lugar por passo.
		var mover: Sprite2D = _pool[0]
		mover.position = _pos(head)
		for i in range(0, count - 2):
			_pool[i] = _pool[i + 1]
		_pool[count - 2] = mover
		for i in range(0, count - 1):
			_cells[i] = _cells[i + 1]
		_cells[count - 1] = next
	_can_turn = true
	_place_head()
	if eats:
		_eat()


func _eat() -> void:
	_score += POINTS_PER_FOOD
	if _score % POINTS_PER_SPEEDUP == 0:
		_faster()
	_spawn_food()
	_update_hud()


func _faster() -> void:
	if _speed < SPEED_LEVELS:
		_speed += 1
		$Step.wait_time = BASE_STEP - STEP_DELTA * float(_speed)


func _spawn_food() -> void:
	var free: Array = []
	for y in range(0, ROWS):
		for x in range(0, COLS):
			var cell: Vector2i = Vector2i(x, y)
			if not _occupied(cell):
				free.append(cell)
	if free.is_empty():
		_finish()
		return
	_food = free[randi_range(0, free.size() - 1)]
	_food_sprite.position = _pos(_food)
	_food_sprite.visible = true


func _reset_snake() -> void:
	_cells.clear()
	_dir = randi_range(0, 3)
	var vector: Vector2i = _dir_vector(_dir)
	# Como no original: a cabeça nasce na casa sorteada e o corpo fica atrás dela.
	var head: Vector2i = Vector2i(randi_range(SPAWN_MARGIN, COLS - SPAWN_MARGIN - 1), randi_range(SPAWN_MARGIN, ROWS - SPAWN_MARGIN - 1))
	var cell: Vector2i = head
	for i in range(1, START_LENGTH):
		cell = cell - vector
	for i in range(0, START_LENGTH):
		_cells.append(cell)
		if i < START_LENGTH - 1:
			_pool[i].position = _pos(cell)
			_pool[i].visible = true
		cell = cell + vector
	_can_turn = true
	_place_head()


func _clear_board() -> void:
	for sprite: Sprite2D in _pool:
		sprite.visible = false
	for sprite: Sprite2D in _heads:
		sprite.visible = false
	_food_sprite.visible = false


func _decorate() -> void:
	# Cobra de amostra no título: a cauda fica à esquerda, a cabeça olha a maçã.
	var cells: Array = [Vector2i(5, 11), Vector2i(6, 11), Vector2i(7, 11), Vector2i(8, 11), Vector2i(9, 11), Vector2i(10, 11), Vector2i(10, 10), Vector2i(10, 9), Vector2i(11, 9), Vector2i(12, 9), Vector2i(13, 9)]
	for i in range(0, cells.size()):
		_pool[i].position = _pos(cells[i])
		_pool[i].visible = true
	_cells.clear()
	_dir = 0
	_head_shown = 0
	_heads[0].position = _pos(Vector2i(14, 9))
	_heads[0].visible = true
	_food = Vector2i(18, 9)
	_food_sprite.position = _pos(_food)
	_food_sprite.visible = true


func _set_controls(shown: bool) -> void:
	$Game/PauseBtn.visible = shown
	$Game/Left.visible = shown
	$Game/Right.visible = shown


func _best_text() -> String:
	if _best > 0:
		return str(_best)
	return "--"


func _update_hud() -> void:
	$Game/Score.text = str(_score)
	var text: String = _best_text()
	$Game/Best.text = text
	$Menu/Best.text = text


func _finish() -> void:
	_state = 3
	$Step.stop()
	var record: bool = false
	if _score > _best:
		_best = _score
		_save_record()
		record = true
	_update_hud()
	_set_controls(false)
	$Result/Heading.text = "Fim de jogo"
	$Result/Detail.text = "Pontuação final  " + str(_score)
	$Result/Record.visible = record
	$Result/Again.visible = true
	$Result/Resume.visible = false
	$Result.visible = true


func _start_game() -> void:
	_state = 1
	_paused = false
	_score = 0
	_speed = 0
	_can_turn = true
	_head_shown = -1
	$Step.wait_time = BASE_STEP
	$Step.stop()
	$Step.paused = false
	$Start.paused = false
	_clear_board()
	_reset_snake()
	_spawn_food()
	_update_hud()
	$Title.visible = false
	$Tagline.visible = false
	$Help.visible = false
	$Menu.visible = false
	$Result.visible = false
	$Ready.visible = true
	$Game.visible = true
	_set_controls(true)
	$Start.start()


func _show_title() -> void:
	_state = 0
	_paused = false
	$Step.stop()
	$Start.stop()
	_clear_board()
	_decorate()
	_update_hud()
	$Title.visible = true
	$Tagline.visible = true
	$Help.visible = true
	$Menu.visible = true
	$Game.visible = false
	$Ready.visible = false
	$Result.visible = false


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


func _save_record() -> void:
	var file: FileAccess = FileAccess.open(RECORD_PATH, FileAccess.WRITE)
	if FileAccess.get_open_error() == OK:
		file.store_string(JSON.stringify({"best": _best}))


func _on_play_pressed() -> void:
	_start_game()


func _on_again_pressed() -> void:
	_start_game()


func _on_menu_pressed() -> void:
	_show_title()


func _on_left_pressed() -> void:
	_turn(-1)


func _on_right_pressed() -> void:
	_turn(1)


func _on_pause_pressed() -> void:
	if _paused or _state == 0 or _state == 3:
		return
	_paused = true
	$Step.paused = true
	$Start.paused = true
	_set_controls(false)
	$Result/Heading.text = "Pausado"
	$Result/Detail.text = "A cobra espera."
	$Result/Record.visible = false
	$Result/Again.visible = false
	$Result/Resume.visible = true
	$Result.visible = true


func _on_resume_pressed() -> void:
	if not _paused:
		return
	_paused = false
	$Step.paused = false
	$Start.paused = false
	$Result.visible = false
	_set_controls(true)


func _on_start_timeout() -> void:
	if _state != 1:
		return
	_state = 2
	$Ready.visible = false
	$Step.start()


func _on_step_timeout() -> void:
	if _state == 2:
		_step()
