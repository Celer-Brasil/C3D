extends MeshInstance3D

@onready var som: AudioStreamPlayer = $Som
@onready var volta: Timer = $Volta
@onready var aviso: Label = $"../HUD/Objetivo"


func entrar(_corpo: Node3D) -> void:
	aviso.text = "Entrega concluída!"
	som.play()
	volta.start()


func voltar() -> void:
	get_tree().change_scene_to_file("res://patio.tscn")
