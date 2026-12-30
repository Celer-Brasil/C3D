extends Node2D

var trace := []
var ticks := 0
var frames := 0

func sample(phase: int) -> void:
	var state := phase
	if Input.is_action_pressed(&"jump"):
		state += 1
	if Input.is_action_just_pressed(&"jump"):
		state += 2
	if Input.is_action_just_released(&"jump"):
		state += 4
	if Input.get_action_strength(&"jump") > 0.0:
		state += 8
	trace.append(state)

func _physics_process(_delta: float) -> void:
	ticks += 1
	if ticks == 4:
		Input.action_press("jump", 0.0)
	if ticks == 5:
		Input.action_press("jump", 0.75)
	if ticks == 6:
		Input.action_release("jump")
	if ticks == 8:
		Input.action_press("jump")
		Input.action_release("jump")
	sample(100)

func _process(_delta: float) -> void:
	frames += 1
	if frames == 1:
		Input.action_press("jump")
		Input.action_release("jump")
	sample(0)
