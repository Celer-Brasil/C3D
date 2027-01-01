extends Control

## Maré Alta: zarpe da enseada e navegue doze milhas até a Ilha do Farol.
## Use A e D, as setas ou os lemes de toque nos cantos. P ou II pausa.

const TOTAL_MILES: float = 12.0
const SECONDS_PER_MILE: float = 5.5
const SCROLL: float = 170.0
const STEER: float = 310.0
const BOAT_Y: float = 450.0
const EDGE: float = 96.0
const SPAWN_Y: float = 120.0
const RECORD_PATH: String = "user://record.json"

@onready var _boat: Sprite2D = $Sea/World/Boat
@onready var _beacon: Sprite2D = $Sea/World/Beacon
var _rocks: Array = []
var _waves: Array = []

var _state: int = 0
var _paused: bool = false
var _miles: float = 0.0
var _time: float = 0.0
var _hull: int = 3
var _boat_x: float = 512.0
var _wind: int = 0
var _wind_left: float = 0.0
var _gust_left: float = 0.0
var _shield: float = 0.0
var _next_rock: float = 0.0
var _wake: float = 0.0
var _clock_text: String = ""
var _tenths: int = -1
var _best: int = 0
var _left_touch: bool = false
var _right_touch: bool = false


func _ready() -> void:
	_rocks = [$Sea/World/Rock0, $Sea/World/Rock1, $Sea/World/Rock2, $Sea/World/Rock3, $Sea/World/Rock4, $Sea/World/Rock5, $Sea/World/Rock6, $Sea/World/Rock7]
	_waves = [$Sea/World/Wave0, $Sea/World/Wave1]
	var data: Variant = _load_record()
	if data is Dictionary and data.get("best") is float:
		_best = int(data.get("best"))
	_show_record()


func _process(delta: float) -> void:
	if Input.is_action_just_pressed("pause"):
		if _paused:
			_on_resume_pressed()
		else:
			_on_pause_pressed()
	if _state == 0 or _state == 3 or _paused:
		return
	if delta > 0.05:
		delta = 0.05
	var speed: float = SCROLL
	if _gust_left > 0.0:
		speed = SCROLL * 1.7
	_time += delta
	_gust_left -= delta
	if _gust_left < 0.0:
		_gust_left = 0.0
	_shield -= delta
	if _shield < 0.0:
		_shield = 0.0
	_wind_left -= delta
	if _wind_left <= 0.0:
		_shift_wind()
	var steer: float = 0.0
	if _left_touch or Input.is_action_pressed("steer_left"):
		steer -= 1.0
	if _right_touch or Input.is_action_pressed("steer_right"):
		steer += 1.0
	_boat_x = clamp(_boat_x + (steer * STEER + float(_wind) * 85.0) * delta, EDGE, 1024.0 - EDGE)
	_boat.position.x = _boat_x
	var step: float = speed * delta
	_scroll_waves(step)
	_scroll_rocks(step)
	if _state == 1:
		_miles += delta / SECONDS_PER_MILE
		if _miles > TOTAL_MILES:
			_miles = TOTAL_MILES
		if _miles >= TOTAL_MILES:
			_state = 2
			_beacon.visible = true
			_beacon.position = Vector2(512.0, -200.0)
	else:
		_beacon.position.y += step * 0.9
		if _beacon.position.y >= 130.0:
			_finish("Farol à vista!", "Travessia concluída com o casco em " + str(_hull) + " de 3.")
	_update_hud()


func _shift_wind() -> void:
	_wind_left = randf_range(3.5, 6.5)
	_gust_left = 0.0
	_wind = 0
	var roll: int = randi_range(0, 4)
	var text: String = "Mar calmo"
	if roll == 0:
		_gust_left = 3.0
		text = "Vento a favor"
	elif roll == 2 or roll == 3:
		_wind = -1
		text = "Rajada pela direita"
	elif roll == 4:
		_wind = 1
		text = "Rajada pela esquerda"
	$Sea/Hud/Wind.text = text


func _scroll_waves(step: float) -> void:
	# Esteira do barco: fica na coluna do leme para o redesenho parcial cobrir pouco.
	_wake += step * 0.6
	if _wake > 28.0:
		_wake = 0.0
	_waves[0].position = Vector2(_boat_x - 34.0, BOAT_Y + 38.0 + _wake)
	_waves[1].position = Vector2(_boat_x + 30.0, BOAT_Y + 52.0 + 28.0 - _wake)


func _scroll_rocks(step: float) -> void:
	_next_rock -= step
	if _next_rock <= 0.0:
		_spawn_rock()
		_next_rock = randf_range(170.0, 300.0)
	for rock: Sprite2D in _rocks:
		if not rock.visible:
			continue
		rock.position.y += step
		if rock.position.y > 700.0:
			rock.visible = false
		elif _shield <= 0.0:
			var dx: float = rock.position.x - _boat_x
			var dy: float = rock.position.y - BOAT_Y
			if dx < 0.0:
				dx = -dx
			if dy < 0.0:
				dy = -dy
			if dx < 52.0 and dy < 50.0:
				rock.visible = false
				_hit()


func _spawn_rock() -> void:
	for rock: Sprite2D in _rocks:
		if rock.visible:
			continue
		rock.position = Vector2(randf_range(EDGE, 1024.0 - EDGE), SPAWN_Y)
		rock.visible = true
		return


func _hit() -> void:
	_hull -= 1
	_shield = 1.6
	$Sea/Hud/HullFill.size = Vector2(272.0 * float(_hull) / 3.0, 28.0)
	if _hull <= 0:
		_finish("Naufrágio nas rochas", "O casco não resistiu. Tente outra rota.")


func _finish(title: String, detail: String) -> void:
	_state = 3
	var seconds: int = int(_time)
	if title == "Farol à vista!" and (_best == 0 or seconds < _best):
		_best = seconds
		_save_record()
	$Result/Heading.text = title
	$Result/Detail.text = detail
	$Result/Resume.visible = false
	$Result.visible = true
	$Sea/Controls.visible = false
	_left_touch = false
	_right_touch = false
	_show_record()


func _update_hud() -> void:
	var text: String = "%02d:%02d" % [int(_time) / 60, int(_time) % 60]
	if text != _clock_text:
		_clock_text = text
		$Sea/Hud/Clock.text = text
	var tenths: int = int(_miles * 10.0)
	if tenths != _tenths:
		_tenths = tenths
		$Sea/Hud/MilesFill.size = Vector2(452.0 * _miles / TOTAL_MILES, 32.0)
		$Sea/Hud/MilesLabel.text = "Milhas  %d.%d de %d" % [tenths / 10, tenths % 10, int(TOTAL_MILES)]


func _show_record() -> void:
	if _best > 0:
		$Record.text = "Melhor travessia  %02d:%02d" % [_best / 60, _best % 60]
	else:
		$Record.text = "Melhor travessia  --:--"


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


func _on_route_toggled(active: bool) -> void:
	if active:
		$Route.text = "Ocultar rota"
		$Info.text = "Rumo a nordeste\n12 milhas até o farol"
	else:
		$Route.text = "Mostrar rota"
		$Info.text = "Vento a favor\nMar calmo na enseada"
	$Sail.disabled = not active


func _on_sail_pressed() -> void:
	_start()


func _on_again_pressed() -> void:
	_start()


func _on_menu_pressed() -> void:
	_state = 0
	_paused = false
	$Sea.visible = false
	$Result.visible = false
	$Card.visible = true
	$Art.visible = true
	$Pill.visible = true
	$Stage.visible = true
	$Title.visible = true
	$Info.visible = true
	$Route.visible = true
	$Sail.visible = true
	$Record.visible = true


func _on_left_down() -> void:
	_left_touch = true


func _on_left_up() -> void:
	_left_touch = false


func _on_right_down() -> void:
	_right_touch = true


func _on_right_up() -> void:
	_right_touch = false


func _on_pause_pressed() -> void:
	if _state != 1 and _state != 2:
		return
	_paused = true
	$Sea/Controls.visible = false
	_left_touch = false
	_right_touch = false
	$Result/Heading.text = "Pausado"
	$Result/Detail.text = "O barco espera na enseada."
	$Result/Resume.visible = true
	$Result.visible = true


func _on_resume_pressed() -> void:
	$Result.visible = false
	$Sea/Controls.visible = true
	_paused = false


func _start() -> void:
	_state = 1
	_paused = false
	_miles = 0.0
	_time = 0.0
	_hull = 3
	_boat_x = 512.0
	_wind = 0
	_gust_left = 0.0
	_shield = 0.0
	_next_rock = 2.5
	_wind_left = 2.0
	_clock_text = ""
	_tenths = -1
	_boat.position = Vector2(_boat_x, BOAT_Y)
	_beacon.visible = false
	for rock: Sprite2D in _rocks:
		rock.visible = false
	_wake = 0.0
	$Sea/Hud/HullFill.size = Vector2(272.0, 28.0)
	$Sea/Hud/Wind.text = "Vento a favor"
	_update_hud()
	$Card.visible = false
	$Art.visible = false
	$Pill.visible = false
	$Stage.visible = false
	$Title.visible = false
	$Info.visible = false
	$Route.visible = false
	$Sail.visible = false
	$Record.visible = false
	$Result.visible = false
	$Sea.visible = true
	$Sea/Controls.visible = true
