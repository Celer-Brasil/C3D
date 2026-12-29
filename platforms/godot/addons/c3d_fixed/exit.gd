@tool
extends "target.gd"
## Referencia por identificador para evitar dependencias circulares entre portas.
@export var destination: StringName
@export var spawn: Vector3
@export_range(-180, 180, 0.1, "degrees") var heading: float
## Item consumido ao abrir o destino pela primeira vez. Vazio para passagem livre.
@export var key: StringName


func _init() -> void:
	reach = 1.2
	free_radius = 1.0
