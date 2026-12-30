extends MeshInstance3D

@export var giro := 1.6


func _process(delta: float) -> void:
	rotate_y(giro * delta)
