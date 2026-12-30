extends MeshInstance3D

@onready var jogador: CharacterBody3D = $"../Marujo"
@onready var praia = $".."
@export var corte := true


func _process(_delta: float) -> void:
	var p := jogador.global_position
	var usar_machado := Expedicao.machado and (p.x < 0.0 or not Expedicao.picareta)
	visible = usar_machado if corte else Expedicao.picareta and not usar_machado
	position = p
	rotation.y = praia.golpe * 5.5
