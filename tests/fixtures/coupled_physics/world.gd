extends Node

var tick := 0

func _physics_process(_delta: float) -> void:
	tick += 1
	if tick == 10:
		$Corner.apply_central_impulse(Vector3(0,0,5))
	if tick == 21:
		$Link2C.apply_central_impulse(Vector2(-65,25))
		$Link3C.apply_central_impulse(Vector3(-0.65,-0.25,0.8))
	if tick == 31:
		$Sled.apply_central_impulse(Vector2(-220,0))
		$Split.apply_central_impulse(Vector2(210,0))
		$Corner.apply_central_impulse(Vector3(0,0,-6))
