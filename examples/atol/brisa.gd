extends MeshInstance3D

@export var fase := 0.0
@export var vigor := 0.08
var tempo := 0.0


func _process(delta: float) -> void:
	tempo += delta
	var onda := sin(tempo * 2.3 + fase) + sin(tempo * 3.71 + fase * 0.5) * 0.4
	position = Vector3(vigor * onda, 0.0, 0.0)
