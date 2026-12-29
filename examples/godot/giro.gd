extends MeshInstance3D

@export var voltas: float = 0.25
var fator := 1.0


func acelerar(multiplicador: float) -> void:
	fator = multiplicador


func normalizar() -> void:
	fator = 1.0


func _process(delta: float) -> void:
	var angulo := TAU * voltas * delta
	rotate_y(angulo * fator)
