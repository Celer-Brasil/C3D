extends Control

## Jogo da Velha: port do Tic Tac Toe (ES5) do CelerOS para a Guition S31.
## Alinhe três casas (linha, coluna ou diagonal). X, em ciano, começa; O é magenta.
## Toque numa casa vazia. No teclado, 1 a 9 do numérico (as teclas formam o
## tabuleiro) ou as setas com Enter. P ou Esc pausa. Em 1 jogador o bot joga de O:
## Fácil sorteia, Médio erra 40% das vezes e Impossível usa minimax com poda.

const RECORD_PATH: String = "user://record.json"
const EMPTY: int = 0
const X: int = 1
const O: int = 2
const DRAW: int = 3

# telas
const MENU: int = 0
const PLAYING: int = 1
const PAUSED: int = 2
const ENDED: int = 3

# as 8 linhas de vitória, três casas cada, na ordem dos nós em Game/Board/Lines
const WINS: Array = [0, 1, 2, 3, 4, 5, 6, 7, 8, 0, 3, 6, 1, 4, 7, 2, 5, 8, 0, 4, 8, 2, 4, 6]
const CORNERS: Array = [0, 2, 6, 8]
const DIFF_NAMES: Array = ["Fácil", "Médio", "Impossível"]
# partículas do fim: seis por casa da linha vencedora (três casas) ou seis no empate
const PARTS: int = 18
const PARTS_PER_CELL: int = 6
const PART_LIFE: float = 0.6
const PART_SPEED: float = 150.0
const DIRS: Array = [Vector2(1.0, 0.0), Vector2(0.5, 0.866), Vector2(-0.5, 0.866), Vector2(-1.0, 0.0), Vector2(-0.5, -0.866), Vector2(0.5, -0.866)]
const COLOR_X: Color = Color(0.3, 0.95, 1.0, 1.0)
const COLOR_O: Color = Color(1.0, 0.45, 0.95, 1.0)
const COLOR_DRAW: Color = Color(0.62, 0.68, 0.78, 1.0)
# partículas em tom pálido da cor do vencedor, para aparecer sobre as marcas
const SPARK_X: Color = Color(0.75, 1.0, 1.0, 1.0)
const SPARK_O: Color = Color(1.0, 0.75, 1.0, 1.0)
const SPARK_DRAW: Color = Color(0.84, 0.88, 0.94, 1.0)

@onready var _cells: Array = $Game/Board/Cells.get_children()
@onready var _lines: Array = $Game/Board/Lines.get_children()
@onready var _parts: Array = $Game/Board/Parts.get_children()

var _board: Array = [0, 0, 0, 0, 0, 0, 0, 0, 0]
var _xs: Array = []
var _os: Array = []
var _part_pos: Array = []
var _part_vel: Array = []
var _turn: int = X
var _winner: int = EMPTY
var _win_line: int = -1
var _state: int = MENU
var _two_players: bool = false
var _difficulty: int = 1
var _wins: int = 0
var _losses: int = 0
var _draws: int = 0
# o bot estava com a vez quando a partida foi pausada
var _bot_pending: bool = false
# cursor do teclado: casa escolhida e se ele já foi usado (aí fica visível)
var _cursor: int = 4
var _cursor_on: bool = false
var _part_clock: float = PART_LIFE


func _ready() -> void:
	_load_score()
	for i in range(9):
		var kids: Array = _cells[i].get_children()
		_xs.append(kids[0])
		_os.append(kids[1])
	for i in range(PARTS):
		_part_pos.append(Vector2.ZERO)
		_part_vel.append(Vector2.ZERO)
	_show_menu()


func _process(delta: float) -> void:
	# Só leitura de entrada e as partículas curtas do fim: o tabuleiro muda por toque.
	if Input.is_action_just_pressed("pause"):
		if _state == PLAYING:
			_on_pause_pressed()
		elif _state == PAUSED:
			_on_resume_pressed()
	if _state == MENU:
		return
	_read_keys()
	_step_parts(delta)


func _read_keys() -> void:
	if _state != PLAYING:
		return
	# Teclado numérico: 7 8 9 / 4 5 6 / 1 2 3 espelham o tabuleiro.
	if Input.is_action_just_pressed("cell_7"):
		_key_cell(0)
	elif Input.is_action_just_pressed("cell_8"):
		_key_cell(1)
	elif Input.is_action_just_pressed("cell_9"):
		_key_cell(2)
	elif Input.is_action_just_pressed("cell_4"):
		_key_cell(3)
	elif Input.is_action_just_pressed("cell_5"):
		_key_cell(4)
	elif Input.is_action_just_pressed("cell_6"):
		_key_cell(5)
	elif Input.is_action_just_pressed("cell_1"):
		_key_cell(6)
	elif Input.is_action_just_pressed("cell_2"):
		_key_cell(7)
	elif Input.is_action_just_pressed("cell_3"):
		_key_cell(8)
	var moved: bool = false
	if Input.is_action_just_pressed("move_up"):
		if _cursor >= 3:
			_cursor -= 3
			moved = true
	elif Input.is_action_just_pressed("move_down"):
		if _cursor < 6:
			_cursor += 3
			moved = true
	elif Input.is_action_just_pressed("move_left"):
		if _cursor % 3 != 0:
			_cursor -= 1
			moved = true
	elif Input.is_action_just_pressed("move_right"):
		if _cursor % 3 != 2:
			_cursor += 1
			moved = true
	if moved:
		_cursor_on = true
		_place_cursor()
	if Input.is_action_just_pressed("confirm"):
		_cursor_on = true
		_place_cursor()
		_play(_cursor)


func _key_cell(idx: int) -> void:
	_cursor = idx
	_cursor_on = true
	_place_cursor()
	_play(idx)


func _place_cursor() -> void:
	var col: int = _cursor % 3
	var row: int = int(_cursor / 3)
	$Game/Board/Cursor.position = Vector2(float(16 + col * 158), float(16 + row * 158))
	$Game/Board/Cursor.visible = _cursor_on


# ------------------------------------------------------------------ regras ---
# EMPTY enquanto alguém ainda pode vencer, X ou O com três em linha, DRAW cheio.
func _check_board(b: Array) -> int:
	for m in range(0, 24, 3):
		var v: int = b[WINS[m]]
		if v != EMPTY and v == b[WINS[m + 1]] and v == b[WINS[m + 2]]:
			return v
	for i in range(9):
		if b[i] == EMPTY:
			return EMPTY
	return DRAW


# Índice de 0 a 7 da linha vencedora, ou -1. Só depois de alguém vencer.
func _line_of(b: Array) -> int:
	for m in range(0, 24, 3):
		var v: int = b[WINS[m]]
		if v != EMPTY and v == b[WINS[m + 1]] and v == b[WINS[m + 2]]:
			return int(m / 3)
	return -1


# Minimax com poda alfa-beta, como no original. O (bot) maximiza, X minimiza.
func _minimax(b: Array, depth: int, bot: bool, alpha: int, beta: int) -> int:
	var r: int = _check_board(b)
	if r != EMPTY:
		if r == O:
			return 10 - depth
		if r == X:
			return depth - 10
		return 0
	if depth > 8:
		return 0
	var best: int = -99
	if not bot:
		best = 99
	for i in range(9):
		if b[i] != EMPTY:
			continue
		if bot:
			b[i] = O
		else:
			b[i] = X
		var s: int = _minimax(b, depth + 1, not bot, alpha, beta)
		b[i] = EMPTY
		if bot:
			if s > best:
				best = s
			if best > alpha:
				alpha = best
		else:
			if s < best:
				best = s
			if best < beta:
				beta = best
		if beta <= alpha:
			break
	return best


# A jogada do bot: Fácil sempre sorteia, Médio sorteia em 40% das vezes e
# Impossível joga o minimax. Empates no placar do minimax são decididos no acaso.
func _choose_move() -> int:
	var empty: Array = []
	for i in range(9):
		if _board[i] == EMPTY:
			empty.append(i)
	if empty.is_empty():
		return -1
	var lucky: bool = _difficulty == 0
	if _difficulty == 1 and randf_range(0.0, 1.0) > 0.6:
		lucky = true
	if lucky:
		return empty[randi_range(0, empty.size() - 1)]
	if empty.size() == 9:
		# Primeira jogada: centro ou um canto, sem gastar o minimax.
		if randf_range(0.0, 1.0) > 0.5:
			return 4
		return CORNERS[randi_range(0, 3)]
	var choice: int = -1
	var best_score: int = -99
	for i in range(empty.size()):
		var spot: int = empty[i]
		_board[spot] = O
		var s: int = _minimax(_board, 0, false, -99, 99)
		_board[spot] = EMPTY
		if s > best_score:
			choice = spot
			best_score = s
		elif s == best_score and randf_range(0.0, 1.0) > 0.5:
			choice = spot
	return choice


# ------------------------------------------------------------------ estado ---
func _play(idx: int) -> void:
	# Só na vez de um jogador humano e só em casa vazia.
	if _state != PLAYING or _board[idx] != EMPTY:
		return
	if not _two_players and _turn == O:
		return
	_place(idx, _turn)
	_after_move()
	if _winner == EMPTY:
		if _turn == X:
			_turn = O
		else:
			_turn = X
		if not _two_players and _turn == O:
			$Bot.start()
	_refresh_status()


func _touch_cell(idx: int) -> void:
	_cursor_on = false
	$Game/Board/Cursor.visible = false
	_play(idx)


func _place(idx: int, who: int) -> void:
	_board[idx] = who
	if who == X:
		_xs[idx].visible = true
	else:
		_os[idx].visible = true
	_cells[idx].disabled = true


func _after_move() -> void:
	var r: int = _check_board(_board)
	if r == EMPTY:
		return
	_finish(r)


func _finish(who: int) -> void:
	_winner = who
	_win_line = -1
	$Bot.stop()
	_bot_pending = false
	_set_cells(false)
	if who == X:
		_wins += 1
		_win_line = _line_of(_board)
		$Game/Board/Lines.modulate = COLOR_X
	elif who == O:
		_losses += 1
		_win_line = _line_of(_board)
		$Game/Board/Lines.modulate = COLOR_O
	else:
		_draws += 1
	_save_score()
	if _win_line >= 0:
		_lines[_win_line].visible = true
	_spawn_parts()
	_state = ENDED
	_refresh_status()
	_refresh_score()
	# Como no original: a linha e as partículas aparecem primeiro, o resultado depois.
	$Result.start()


func _on_bot_timeout() -> void:
	if _state != PLAYING or _two_players or _turn != O:
		return
	_bot_pending = false
	var idx: int = _choose_move()
	if idx < 0:
		return
	_place(idx, O)
	_after_move()
	if _winner == EMPTY:
		_turn = X
		_refresh_status()


func _on_result_timeout() -> void:
	if _state == ENDED:
		_show_over(false)


func _set_cells(enabled: bool) -> void:
	for i in range(9):
		_cells[i].disabled = not (enabled and _board[i] == EMPTY)


func _start_game() -> void:
	$Bot.stop()
	$Result.stop()
	_bot_pending = false
	for i in range(9):
		_board[i] = EMPTY
		_xs[i].visible = false
		_os[i].visible = false
		_cells[i].disabled = false
	for node: Control in _lines:
		node.visible = false
	_hide_parts()
	_part_clock = PART_LIFE
	# X sempre começa, em qualquer modo e em toda rodada (como no original).
	_turn = X
	_winner = EMPTY
	_win_line = -1
	_cursor = 4
	_cursor_on = false
	$Game/Board/Cursor.visible = false
	$Game/PauseBtn.visible = true
	_state = PLAYING
	$Menu.visible = false
	$Over.visible = false
	$Game.visible = true
	_refresh_status()
	_refresh_score()
	if _two_players:
		_set_label($Game/Level, "Dois jogadores")
	else:
		_set_label($Game/Level, "Nível: " + str(DIFF_NAMES[_difficulty]))


func _show_menu() -> void:
	_state = MENU
	$Bot.stop()
	$Result.stop()
	_bot_pending = false
	_winner = EMPTY
	_hide_parts()
	_part_clock = PART_LIFE
	$Over.visible = false
	$Game.visible = false
	$Menu.visible = true
	_refresh_menu()


func _refresh_menu() -> void:
	$Menu/Mode1.button_pressed = not _two_players
	$Menu/Mode2.button_pressed = _two_players
	$Menu/Level0.button_pressed = _difficulty == 0
	$Menu/Level1.button_pressed = _difficulty == 1
	$Menu/Level2.button_pressed = _difficulty == 2
	# No modo de 2 jogadores não há bot, então o nível fica desligado.
	$Menu/Level0.disabled = _two_players
	$Menu/Level1.disabled = _two_players
	$Menu/Level2.disabled = _two_players
	if _two_players:
		_set_label($Menu/LevelLabel, "DOIS JOGADORES: X E O SE REVEZAM")
	else:
		_set_label($Menu/LevelLabel, "NÍVEL DO BOT")
	_refresh_score()


# Só reescreve o texto quando muda, para o redesenho parcial ficar barato.
func _set_label(label: Label, text: String) -> void:
	if label.text != text:
		label.text = text


func _refresh_status() -> void:
	var turn_x: bool = _state == PLAYING and _turn == X
	var turn_o: bool = _state == PLAYING and _turn == O
	$Game/TurnX.visible = turn_x
	$Game/TurnO.visible = turn_o
	$Game/Done.visible = _state == ENDED
	$Game/MarkX.visible = turn_x
	$Game/MarkO.visible = turn_o
	if turn_x:
		if _two_players:
			_set_label($Game/TurnX, "Vez do X")
		else:
			_set_label($Game/TurnX, "Sua vez (X)")
	elif turn_o:
		if _two_players:
			_set_label($Game/TurnO, "Vez do O")
		else:
			_set_label($Game/TurnO, "Bot pensando...")
	elif _state == ENDED:
		_set_label($Game/Done, _result_text())


func _result_text() -> String:
	if _winner == DRAW:
		return "EMPATE"
	if _two_players:
		if _winner == X:
			return "X VENCEU"
		return "O VENCEU"
	if _winner == X:
		return "VITÓRIA"
	return "DERROTA"


func _totals() -> String:
	if _two_players:
		return "X %d · E %d · O %d" % [_wins, _draws, _losses]
	return "Você %d · E %d · Bot %d" % [_wins, _draws, _losses]


func _refresh_score() -> void:
	_set_label($Game/Side/V, str(_wins))
	_set_label($Game/Side/D, str(_losses))
	_set_label($Game/Side/E, str(_draws))
	if _two_players:
		_set_label($Game/Side/VLabel, "Vitórias do X")
		_set_label($Game/Side/DLabel, "Vitórias do O")
	else:
		_set_label($Game/Side/VLabel, "Vitórias")
		_set_label($Game/Side/DLabel, "Derrotas")
	_set_label($Menu/Score, "Placar  " + _totals())


# Painel da direita: Continuar / Recomeçar / Menu na pausa; Jogar de novo / Menu no fim.
func _show_over(paused: bool) -> void:
	var over: bool = not paused
	$Over/HeadPause.visible = paused
	$Over/HeadWinX.visible = over and _winner == X and not _two_players
	$Over/HeadLose.visible = over and _winner == O and not _two_players
	$Over/HeadDraw.visible = over and _winner == DRAW
	$Over/HeadX.visible = over and _winner == X and _two_players
	$Over/HeadO.visible = over and _winner == O and _two_players
	$Over/Resume.visible = paused
	$Over/Restart.visible = paused
	$Over/MenuB.visible = paused
	$Over/Again.visible = over
	$Over/MenuA.visible = over
	if paused:
		_set_label($Over/Detail, "Partida em pausa")
	else:
		_set_label($Over/Detail, _totals())
	$Game/PauseBtn.visible = false
	$Game/MarkX.visible = false
	$Game/MarkO.visible = false
	# O cartão já traz o resultado; o status do topo fica só no instante da linha.
	$Game/Done.visible = false
	$Over.visible = true


# -------------------------------------------------------------- partículas ---
func _cell_center(idx: int) -> Vector2:
	var col: int = idx % 3
	var row: int = int(idx / 3)
	return Vector2(float(91 + col * 158), float(91 + row * 158))


func _hide_parts() -> void:
	for rect: ColorRect in _parts:
		rect.visible = false


func _spawn_parts() -> void:
	var color: Color = SPARK_DRAW
	if _winner == X:
		color = SPARK_X
	elif _winner == O:
		color = SPARK_O
	$Game/Board/Parts.modulate = color
	for k in range(PARTS):
		var idx: int = 4
		if _win_line >= 0:
			idx = WINS[_win_line * 3 + int(k / PARTS_PER_CELL)]
		var speed: float = randf_range(PART_SPEED * 0.5, PART_SPEED)
		_part_pos[k] = _cell_center(idx)
		_part_vel[k] = DIRS[k % 6] * speed
		_parts[k].position = _part_pos[k] - Vector2(5.0, 5.0)
		_parts[k].visible = true
	_part_clock = 0.0


func _step_parts(delta: float) -> void:
	if _part_clock >= PART_LIFE:
		return
	_part_clock += delta
	if _part_clock >= PART_LIFE:
		_hide_parts()
		return
	for k in range(PARTS):
		var origin: Vector2 = _part_pos[k]
		var velocity: Vector2 = _part_vel[k]
		_parts[k].position = origin + velocity * _part_clock - Vector2(5.0, 5.0)


# -------------------------------------------------------------- placar salvo ---
func _load_score() -> void:
	if not FileAccess.file_exists(RECORD_PATH):
		return
	var file: FileAccess = FileAccess.open(RECORD_PATH, FileAccess.READ)
	if FileAccess.get_open_error() != OK:
		return
	var json: JSON = JSON.new()
	if json.parse(file.get_as_text()) != OK:
		return
	var data: Variant = json.get_data()
	if data is Dictionary:
		if data.get("v") is float:
			_wins = maxi(0, int(data.get("v")))
		if data.get("d") is float:
			_losses = maxi(0, int(data.get("d")))
		if data.get("e") is float:
			_draws = maxi(0, int(data.get("e")))


func _save_score() -> void:
	var file: FileAccess = FileAccess.open(RECORD_PATH, FileAccess.WRITE)
	if FileAccess.get_open_error() == OK:
		file.store_string(JSON.stringify({"v": _wins, "d": _losses, "e": _draws}))


# ------------------------------------------------------------------- botões ---
func _on_play_pressed() -> void:
	_start_game()


func _on_mode1_pressed() -> void:
	_two_players = false
	_refresh_menu()


func _on_mode2_pressed() -> void:
	_two_players = true
	_refresh_menu()


func _on_level0_pressed() -> void:
	_difficulty = 0
	_refresh_menu()


func _on_level1_pressed() -> void:
	_difficulty = 1
	_refresh_menu()


func _on_level2_pressed() -> void:
	_difficulty = 2
	_refresh_menu()


func _on_pause_pressed() -> void:
	if _state != PLAYING:
		return
	_state = PAUSED
	_bot_pending = not _two_players and _turn == O
	$Bot.stop()
	_set_cells(false)
	$Game/Board/Cursor.visible = false
	_show_over(true)


func _on_resume_pressed() -> void:
	if _state != PAUSED:
		return
	_state = PLAYING
	$Over.visible = false
	$Game/PauseBtn.visible = true
	_set_cells(true)
	# Se o bot estava pensando, ele recomeça a espera do zero (como no original).
	if _bot_pending:
		$Bot.start()
	_refresh_status()


func _on_restart_pressed() -> void:
	if _state == PAUSED:
		_start_game()


func _on_again_pressed() -> void:
	if _state == ENDED:
		_start_game()


func _on_menu_pressed() -> void:
	_show_menu()


func _on_cell0_pressed() -> void:
	_touch_cell(0)


func _on_cell1_pressed() -> void:
	_touch_cell(1)


func _on_cell2_pressed() -> void:
	_touch_cell(2)


func _on_cell3_pressed() -> void:
	_touch_cell(3)


func _on_cell4_pressed() -> void:
	_touch_cell(4)


func _on_cell5_pressed() -> void:
	_touch_cell(5)


func _on_cell6_pressed() -> void:
	_touch_cell(6)


func _on_cell7_pressed() -> void:
	_touch_cell(7)


func _on_cell8_pressed() -> void:
	_touch_cell(8)


# Marca a casa indicada como um toque faria. Serve para testes e screenshots.
func _cell(index: int) -> void:
	_touch_cell(index)
