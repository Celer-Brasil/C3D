extends Node3D

var pauses := 0
var resumes := 0
var game_clock := 0
var menu_clock := 0
var timeouts := 0
var progress := 0.0
var blocked := 0.0

func _ready():
	_real_timer()
	_game_timer()
	_physics_timer()
	create_tween().set_pause_mode(Tween.TWEEN_PAUSE_PROCESS).tween_property(self, "progress", 1.0, 0.1)
	$Off/Overlay.create_tween().set_pause_mode(Tween.TWEEN_PAUSE_STOP).tween_property(self, "blocked", 1.0, 0.1)

func _real_timer():
	await get_tree().create_timer(0.12).timeout
	timeouts += 1

func _game_timer():
	await get_tree().create_timer(0.12, false).timeout
	timeouts += 2

func _physics_timer():
	await get_tree().create_timer(0.12, true, true).timeout
	timeouts += 4

func _game_time():
	game_clock += 1

func _menu_time():
	menu_clock += 1

func _pause():
	pauses += 1
	get_tree().paused = true

func _resume():
	resumes += 1
	get_tree().set_pause(false)

func switch_modes():
	$Game/Clock.set_paused(true)
	$Menu.process_mode = Node.PROCESS_MODE_ALWAYS
	$Game.set_process_mode(Node.PROCESS_MODE_DISABLED)
	var overlay := $Off/Overlay
	overlay.set_process(false)
	overlay.set_physics_process(false)
	overlay.set_process_input(false)
	overlay.set_process_unhandled_input(false)

func status() -> int:
	var result := 0
	if $Game/Clock.is_paused():
		result += 8192
	if get_tree().is_paused():
		result += 1
	if $Game.can_process():
		result += 2
	if $Menu/Inherited.can_process():
		result += 4
	if $Off/Overlay.can_process():
		result += 8
	if $Off/Overlay.is_processing():
		result += 16
	if $Off/Overlay.is_physics_processing():
		result += 32
	if $Off/Overlay.is_processing_input():
		result += 64
	if $Off/Overlay.is_processing_unhandled_input():
		result += 128
	return result + 256 * $Menu.process_mode + 1024 * $Game.get_process_mode()

func disable_ball(option: int):
	$Rig/Ball.set_disable_mode(option)
	$Rig.process_mode = Node.PROCESS_MODE_DISABLED

func enable_ball():
	$Rig.process_mode = Node.PROCESS_MODE_INHERIT
