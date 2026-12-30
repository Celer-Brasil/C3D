extends MeshInstance3D

# O siri mira antes de correr. Sair da linha de ataque abre uma janela para o golpe.
@export var lado := 1.0
@onready var heroi: CharacterBody3D = $"../Marujo"
@onready var praia = $".."
var fase := 0
var tempo := 0.0
var alvo := Vector3.ZERO
var passo := 0.0


func _process(delta: float) -> void:
	var p := heroi.global_position
	var perto := position.distance_to(p)
	var ritmo := 0.0
	tempo -= delta
	passo += delta
	if fase == 0:
		alvo = Vector3(lado * (3.1 + 1.72 * sin(passo)), 0.41, -0.39)
		ritmo = 1.9
		if perto < 2.45 and p.z < 1.85:
			fase = 1
			tempo = 0.72
			alvo = Vector3(p.x, 0.41, p.z)
	elif fase == 1:
		rotation.y = 0.38 * sin(tempo * 30.0)
		if tempo <= 0.0:
			fase = 2
			tempo = 0.45
	elif fase == 2:
		ritmo = 5.3
		if perto < 0.82 and praia.imune <= 0.0:
			if Expedicao.escudos > 0:
				Expedicao.escudos -= 1
			praia.imune = 1.6
			tempo = 0.0
		if tempo <= 0.0:
			fase = 3
			tempo = 1.35
	else:
		rotation.y = tempo * 4.0
		if tempo <= 0.0:
			fase = 0
	if ritmo > 0.0:
		rotation.y = atan2(position.x - alvo.x, position.z - alvo.z)
		position = position.move_toward(alvo, ritmo * delta)
