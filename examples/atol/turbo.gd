extends MeshInstance3D

@onready var lancha: MeshInstance3D = $"../Barco/Lancha"


func _ready() -> void:
	visible = Expedicao.nivel >= 2
	global_transform = lancha.global_transform


func _process(_delta: float) -> void:
	visible = Expedicao.nivel >= 2
	global_transform = lancha.global_transform
