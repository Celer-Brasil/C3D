extends Node2D

var hits := 0

func _ready() -> void:
	$Ball.apply_central_impulse(Vector2(40, 0))

func _on_gate(_body: Node2D) -> void:
	hits += 1

func set_ball_frozen(value: bool) -> void:
	$Ball.freeze = value
