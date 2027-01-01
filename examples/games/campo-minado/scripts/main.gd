extends Control

## Campo Minado: abra todas as casas que não escondem minas.
## Toque abre a casa; segure o dedo (ou ligue Bandeira) para marcar uma mina.
## Port do Minesweeper de Awfy (MIT) para a tela de 1024 x 600 da S31.

const TILE = preload("res://scenes/tile.tscn")

# Faces das casas em três tamanhos. A S31 desenha cada textura no tamanho natural,
# por isso não há escala: 40 px no fácil, 30 px no médio, 26 px no difícil.
const HIDDEN_40 = preload("res://sprites/hidden-40.svg")
const SAFE_40 = preload("res://sprites/safe-40.svg")
const FLAG_40 = preload("res://sprites/flag-40.svg")
const MINE_40 = preload("res://sprites/mine-40.svg")
const HIT_40 = preload("res://sprites/mine-hit-40.svg")
const ONE_40 = preload("res://sprites/n1-40.svg")
const TWO_40 = preload("res://sprites/n2-40.svg")
const THREE_40 = preload("res://sprites/n3-40.svg")
const FOUR_40 = preload("res://sprites/n4-40.svg")
const FIVE_40 = preload("res://sprites/n5-40.svg")
const SIX_40 = preload("res://sprites/n6-40.svg")
const SEVEN_40 = preload("res://sprites/n7-40.svg")
const EIGHT_40 = preload("res://sprites/n8-40.svg")
const HIDDEN_30 = preload("res://sprites/hidden-30.svg")
const SAFE_30 = preload("res://sprites/safe-30.svg")
const FLAG_30 = preload("res://sprites/flag-30.svg")
const MINE_30 = preload("res://sprites/mine-30.svg")
const HIT_30 = preload("res://sprites/mine-hit-30.svg")
const ONE_30 = preload("res://sprites/n1-30.svg")
const TWO_30 = preload("res://sprites/n2-30.svg")
const THREE_30 = preload("res://sprites/n3-30.svg")
const FOUR_30 = preload("res://sprites/n4-30.svg")
const FIVE_30 = preload("res://sprites/n5-30.svg")
const SIX_30 = preload("res://sprites/n6-30.svg")
const SEVEN_30 = preload("res://sprites/n7-30.svg")
const EIGHT_30 = preload("res://sprites/n8-30.svg")
const HIDDEN_26 = preload("res://sprites/hidden-26.svg")
const SAFE_26 = preload("res://sprites/safe-26.svg")
const FLAG_26 = preload("res://sprites/flag-26.svg")
const MINE_26 = preload("res://sprites/mine-26.svg")
const HIT_26 = preload("res://sprites/mine-hit-26.svg")
const ONE_26 = preload("res://sprites/n1-26.svg")
const TWO_26 = preload("res://sprites/n2-26.svg")
const THREE_26 = preload("res://sprites/n3-26.svg")
const FOUR_26 = preload("res://sprites/n4-26.svg")
const FIVE_26 = preload("res://sprites/n5-26.svg")
const SIX_26 = preload("res://sprites/n6-26.svg")
const SEVEN_26 = preload("res://sprites/n7-26.svg")
const EIGHT_26 = preload("res://sprites/n8-26.svg")

# estado de uma casa
const SAFE: int = 0
const CAUTION: int = 1
const MINE: int = 2

# posição de cada face dentro de um tamanho (13 faces por tamanho)
const FACE_HIDDEN: int = 0
const FACE_SAFE: int = 1
const FACE_FLAG: int = 2
const FACE_MINE: int = 3
const FACE_HIT: int = 4
const FACE_ONE: int = 5
const FACES: int = 13

# estado da partida
const PLAYING: int = 0
const LOST: int = 1
const WON: int = 2

# o pool cobre a maior grade: 30 colunas x 16 linhas
const POOL: int = 480
const MIN_ROWS: int = 4
const MAX_ROWS: int = 16
const MIN_COLS: int = 4
const MAX_COLS: int = 30

# área do tabuleiro na tela (o painel lateral ocupa x 8..216)
const BOARD_X: float = 224.0
const BOARD_Y: float = 8.0
const BOARD_W: float = 792.0
const BOARD_H: float = 584.0

@onready var _mines_label: Label = $Mines
@onready var _time_label: Label = $Time
@onready var _message: Label = $Message
@onready var _timer: Timer = $Timer
@onready var _flag_button: Button = $Flag
@onready var _rows_value: Label = $RowsValue
@onready var _cols_value: Label = $ColsValue
@onready var _mines_value: Label = $MinesValue

# todas as casas já criadas (POOL), ocultas ou em uso
var _pool: Array = []
# as casas da grade atual, na ordem linha a linha
var _grid: Array = []
# as 39 faces: [_tamanho * FACES + face]
var _faces: Array = []
var _rows: int = 9
var _cols: int = 9
var _mines: int = 10
# lado da casa em pixels (40, 30 ou 26) e o índice do tamanho (0, 1, 2)
var _cell: int = 40
var _size: int = 0
var _state: int = 0
var _first_click: bool = true
var _flags: int = 0
var _seconds: int = 0
# com o modo bandeira ligado, um toque simples marca em vez de abrir
var _flag_mode: bool = false
var _custom_rows: int = 12
var _custom_cols: int = 18
var _custom_mines: int = 30
var _mines_text: String = ""
var _time_text: String = ""


func _ready() -> void:
	_build_faces()
	# Pool único: as casas nascem ocultas uma única vez e depois só mudam de
	# lugar e de face. Nada é instanciado ou destruído durante a partida.
	for i in range(POOL):
		var tile: Tile = TILE.instantiate()
		add_child(tile)
		tile.visible = false
		tile.game = self
		tile.virtual_pos = i
		_pool.append(tile)
	_refresh_setup()
	_new_game(9, 9, 10)


func _build_faces() -> void:
	var faces40: Array = []
	faces40.append(HIDDEN_40)
	faces40.append(SAFE_40)
	faces40.append(FLAG_40)
	faces40.append(MINE_40)
	faces40.append(HIT_40)
	faces40.append(ONE_40)
	faces40.append(TWO_40)
	faces40.append(THREE_40)
	faces40.append(FOUR_40)
	faces40.append(FIVE_40)
	faces40.append(SIX_40)
	faces40.append(SEVEN_40)
	faces40.append(EIGHT_40)
	var faces30: Array = []
	faces30.append(HIDDEN_30)
	faces30.append(SAFE_30)
	faces30.append(FLAG_30)
	faces30.append(MINE_30)
	faces30.append(HIT_30)
	faces30.append(ONE_30)
	faces30.append(TWO_30)
	faces30.append(THREE_30)
	faces30.append(FOUR_30)
	faces30.append(FIVE_30)
	faces30.append(SIX_30)
	faces30.append(SEVEN_30)
	faces30.append(EIGHT_30)
	var faces26: Array = []
	faces26.append(HIDDEN_26)
	faces26.append(SAFE_26)
	faces26.append(FLAG_26)
	faces26.append(MINE_26)
	faces26.append(HIT_26)
	faces26.append(ONE_26)
	faces26.append(TWO_26)
	faces26.append(THREE_26)
	faces26.append(FOUR_26)
	faces26.append(FIVE_26)
	faces26.append(SIX_26)
	faces26.append(SEVEN_26)
	faces26.append(EIGHT_26)
	_faces.append(faces40)
	_faces.append(faces30)
	_faces.append(faces26)


func _face(kind: int) -> Variant:
	return _faces[_size][kind]


# Começa uma partida nova com a grade indicada, reusando as casas do pool.
func _new_game(rows: int, cols: int, mines: int) -> void:
	_rows = rows
	_cols = cols
	_mines = mines
	_cell = _cell_size(cols, rows)
	if _cell == 40:
		_size = 0
	elif _cell == 30:
		_size = 1
	else:
		_size = 2
	_state = PLAYING
	_first_click = true
	_flags = 0
	_seconds = 0
	_timer.stop()
	_message.text = ""
	_mines_text = ""
	_time_text = ""
	_layout_grid()
	_update_mines()
	_update_time()


# O maior tamanho de casa que cabe na área do tabuleiro.
func _cell_size(cols: int, rows: int) -> int:
	if cols * 40 <= BOARD_W and rows * 40 <= BOARD_H:
		return 40
	if cols * 30 <= BOARD_W and rows * 30 <= BOARD_H:
		return 30
	return 26


# Mostra as casas da grade, centralizadas, e oculta as demais.
func _layout_grid() -> void:
	var count: int = _rows * _cols
	var ox: float = BOARD_X + float(int((BOARD_W - float(_cols * _cell)) / 2.0))
	var oy: float = BOARD_Y + float(int((BOARD_H - float(_rows * _cell)) / 2.0))
	var side: float = float(_cell)
	var hidden: Variant = _face(FACE_HIDDEN)
	_grid.clear()
	for i in range(POOL):
		var tile: Tile = _pool[i]
		if i >= count:
			if tile.visible:
				tile.visible = false
			continue
		tile.visible = true
		tile.position = Vector2(ox + float((i % _cols) * _cell), oy + float(int(i / _cols) * _cell))
		tile.size = Vector2(side, side)
		tile.texture_normal = hidden
		# int(): no perfil ES5 a divisao e real mesmo entre inteiros, e a linha vira fracionaria.
		tile.row = int(i / _cols)
		tile.column = i % _cols
		tile.virtual_pos = i
		tile.state = SAFE
		tile.mines_nearby = 0
		tile.is_hidden = true
		tile.is_flagged = false
		_grid.append(tile)


# Chamado por uma casa ao receber um toque.
func on_tile_pressed(virtual_pos: int, mouse_button: int) -> void:
	if _state != PLAYING:
		return
	var tile: Tile = _grid[virtual_pos]
	if not tile.is_hidden:
		return
	var flag: bool = mouse_button == MOUSE_BUTTON_RIGHT
	if _flag_mode and mouse_button == MOUSE_BUTTON_LEFT:
		flag = true
	if flag:
		_toggle_flag(tile)
		return
	if tile.is_flagged:
		return
	# as minas só são sorteadas na primeira jogada, longe dela
	if _first_click:
		_assign_mines(tile)
		_first_click = false
		_timer.start()
	_reveal(tile)
	_update_mines()
	if _state == PLAYING and _hidden_count() == _mines:
		_win()


func _toggle_flag(tile: Tile) -> void:
	tile.is_flagged = not tile.is_flagged
	if tile.is_flagged:
		_flags += 1
		tile.texture_normal = _face(FACE_FLAG)
	else:
		_flags -= 1
		tile.texture_normal = _face(FACE_HIDDEN)
	_update_mines()


# Sorteia as minas, deixando a casa tocada e as vizinhas livres, e conta as
# minas ao redor de cada casa.
func _assign_mines(first: Tile) -> void:
	var free: Array = []
	for tile: Tile in _grid:
		if tile.row < first.row - 1 or tile.row > first.row + 1:
			free.append(tile)
		elif tile.column < first.column - 1 or tile.column > first.column + 1:
			free.append(tile)
	free.shuffle()
	for i in range(_mines):
		var mine: Tile = free.pop_back()
		mine.state = MINE
	for tile: Tile in _grid:
		if tile.state == MINE:
			continue
		var count: int = 0
		var nearby: Array = _nearby(tile)
		for other: Tile in nearby:
			if other.state == MINE:
				count += 1
		if count > 0:
			tile.state = CAUTION
			tile.mines_nearby = count


# Casas vizinhas que existem na grade.
func _nearby(tile: Tile) -> Array:
	var result: Array = []
	for dy in range(-1, 2):
		for dx in range(-1, 2):
			if dx == 0 and dy == 0:
				continue
			var c: int = tile.column + dx
			var r: int = tile.row + dy
			if c < 0 or r < 0 or c >= _cols or r >= _rows:
				continue
			result.append(_grid[r * _cols + c])
	return result


# Abre a casa e, se ela não tem minas vizinhas, espalha pelas vizinhas até
# chegar nos números. Usa uma pilha em vez de recursão.
func _reveal(start: Tile) -> void:
	var stack: Array = []
	stack.append(start)
	while stack.size() > 0:
		var tile: Tile = stack.pop_back()
		if not tile.is_hidden:
			continue
		_open(tile)
		if tile.state == MINE:
			_lose(tile)
			return
		if tile.state == CAUTION:
			continue
		var nearby: Array = _nearby(tile)
		for other: Tile in nearby:
			if other.is_hidden:
				stack.append(other)


func _open(tile: Tile) -> void:
	tile.is_hidden = false
	if tile.is_flagged:
		tile.is_flagged = false
		_flags -= 1
	var kind: int = FACE_SAFE
	if tile.state == MINE:
		kind = FACE_MINE
	elif tile.state == CAUTION:
		kind = FACE_ONE + tile.mines_nearby
	tile.texture_normal = _face(kind)


func _lose(hit: Tile) -> void:
	_state = LOST
	_timer.stop()
	hit.texture_normal = _face(FACE_HIT)
	for tile: Tile in _grid:
		if tile.is_hidden and tile.state == MINE and not tile.is_flagged:
			tile.is_hidden = false
			tile.texture_normal = _face(FACE_MINE)
	_message.text = "Explodiu!"


func _win() -> void:
	_state = WON
	_timer.stop()
	for tile: Tile in _grid:
		if tile.is_hidden:
			tile.is_flagged = true
			tile.texture_normal = _face(FACE_FLAG)
	_flags = _mines
	_message.text = "Vitória!"
	_update_mines()


func _hidden_count() -> int:
	var count: int = 0
	for tile: Tile in _grid:
		if tile.is_hidden:
			count += 1
	return count


# Os rótulos só mudam quando o valor exibido muda, para o redesenho parcial
# ficar barato.
func _update_mines() -> void:
	var text: String = "Minas  %03d" % [_mines - _flags]
	if text != _mines_text:
		_mines_text = text
		_mines_label.text = text


func _update_time() -> void:
	var text: String = "Tempo  %02d:%02d" % [_seconds / 60, _seconds % 60]
	if text != _time_text:
		_time_text = text
		_time_label.text = text


func _refresh_setup() -> void:
	_rows_value.text = str(_custom_rows)
	_cols_value.text = str(_custom_cols)
	_mines_value.text = str(_custom_mines)


func _clamp_mines() -> void:
	_custom_mines = clamp(_custom_mines, 5, _custom_rows * _custom_cols - 9)


func _on_timer_timeout() -> void:
	_seconds += 1
	_update_time()


func _on_easy_pressed() -> void:
	_new_game(9, 9, 10)


func _on_medium_pressed() -> void:
	_new_game(16, 16, 40)


func _on_hard_pressed() -> void:
	_new_game(16, 30, 99)


func _on_new_game_pressed() -> void:
	_new_game(_rows, _cols, _mines)


func _on_flag_toggled(active: bool) -> void:
	_flag_mode = active


# Cada ajuste do personalizado começa outra partida com a nova grade.
func _on_rows_minus() -> void:
	_step(0, -1)


func _on_rows_plus() -> void:
	_step(0, 1)


func _on_cols_minus() -> void:
	_step(1, -1)


func _on_cols_plus() -> void:
	_step(1, 1)


func _on_mines_minus() -> void:
	_step(2, -5)


func _on_mines_plus() -> void:
	_step(2, 5)


func _step(field: int, delta: int) -> void:
	if field == 0:
		_custom_rows = clamp(_custom_rows + delta, MIN_ROWS, MAX_ROWS)
	elif field == 1:
		_custom_cols = clamp(_custom_cols + delta, MIN_COLS, MAX_COLS)
	else:
		_custom_mines = _custom_mines + delta
	_clamp_mines()
	_refresh_setup()
	_new_game(_custom_rows, _custom_cols, _custom_mines)


# Abre a casa na coluna col e na linha lin. Serve para testes e screenshots.
func _abrir(col: int, lin: int) -> void:
	on_tile_pressed(lin * _cols + col, MOUSE_BUTTON_LEFT)


# Marca a casa na coluna col e na linha lin. Serve para testes e screenshots.
func _bandeirar(col: int, lin: int) -> void:
	on_tile_pressed(lin * _cols + col, MOUSE_BUTTON_RIGHT)


# As duas funções seguintes recebem um único argumento porque é o que o
# examples/shots.gd aceita.
func _abrir_id(index: int) -> void:
	on_tile_pressed(index, MOUSE_BUTTON_LEFT)


func _bandeira_id(index: int) -> void:
	on_tile_pressed(index, MOUSE_BUTTON_RIGHT)


# Liga ou desliga o botão Bandeira como um toque nele faria. Serve para screenshots.
func _modo_bandeira(active: bool) -> void:
	_flag_button.button_pressed = active


# Abre a primeira mina: serve para capturar a tela de derrota.
func _demo_derrota() -> void:
	if _first_click:
		on_tile_pressed(0, MOUSE_BUTTON_LEFT)
	for tile: Tile in _grid:
		if tile.is_hidden and tile.state == MINE:
			on_tile_pressed(tile.virtual_pos, MOUSE_BUTTON_LEFT)
			return


# Abre todas as casas livres: serve para capturar a tela de vitória.
func _demo_vitoria() -> void:
	if _first_click:
		on_tile_pressed(0, MOUSE_BUTTON_LEFT)
	for tile: Tile in _grid:
		if _state != PLAYING:
			return
		if tile.is_hidden and tile.state != MINE:
			on_tile_pressed(tile.virtual_pos, MOUSE_BUTTON_LEFT)
