extends Node

var hits := 0

func _on_gate(_body: Node2D) -> void:
	hits += 1
	$Door.apply_torque_impulse(Vector3(0, 5, 0))
