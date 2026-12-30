extends Node3D

var hits := 0

func _physics_process(delta: float) -> void:
	$Player.velocity += $Player.get_gravity() * delta
	$Player.move_and_slide()

func _on_area(_body: Node3D) -> void:
	hits += 1

func set_ball_frozen(value: bool) -> void:
	$Ball.freeze = value
