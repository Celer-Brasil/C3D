extends MeshInstance3D

signal chegada(fator: float)

@export var efeito: PackedScene
@export var subida := Vector3(0.0, 1.2, 0.0)
@onready var marcador = $"../Marcador"
@onready var curto = $"../TracoCurto"
@onready var longo = $"../TracoLongo"
@onready var tempo: Timer = $Tempo
@onready var som: AudioStreamPlayer = $Som
@onready var avancar: Timer = $Avancar
@onready var aviso: Label = $"../HUD/Objetivo"
var concluido := false
var onda: MeshInstance3D


func _ready() -> void:
	mostrar_resultado(false)


func mostrar_resultado(sucesso: bool) -> void:
	concluido = sucesso
	marcador.visible = not sucesso
	curto.visible = sucesso
	longo.visible = sucesso


func entrar(_corpo: Node3D) -> void:
	mostrar_resultado(true)
	if not is_instance_valid(onda):
		onda = efeito.instantiate()
		add_child(onda)
	onda.position = Vector3.UP * 0.15
	chegada.emit(6.0)
	tempo.start()
	aviso.text = "A caminho do cais"
	som.play()
	avancar.start()


func sair(_corpo: Node3D) -> void:
	avancar.stop()
	aviso.text = "Alcance o sinal amarelo"
	mostrar_resultado(false)


func _process(delta: float) -> void:
	if is_instance_valid(onda):
		onda.position += subida * delta


func terminar() -> void:
	onda.queue_free()


func proxima_fase() -> void:
	get_tree().change_scene_to_file("res://cais.tscn")
