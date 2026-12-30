extends MeshInstance3D

# Os tres portos nunca aparecem juntos no enquadramento.
@onready var barco: CharacterBody3D = $"../Barco"
const FAROL := Vector3(0.0, 0.063, 1.25)
const BOSQUE := Vector3(-32.0, 0.063, -4.0)
const PEDREIRA := Vector3(40.0, 0.063, 33.0)


func _process(_delta: float) -> void:
	var p := barco.global_position
	var proxima := FAROL
	if p.distance_to(BOSQUE) < p.distance_to(proxima):
		proxima = BOSQUE
	if p.distance_to(PEDREIRA) < p.distance_to(proxima):
		proxima = PEDREIRA
	position = proxima
