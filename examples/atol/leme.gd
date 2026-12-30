extends CharacterBody3D

@export_range(1.0, 12.0) var velocidade := 7.5
@export var impulso := 24.0
@onready var lancha: MeshInstance3D = $Lancha
var rumo := 0.0
var marcha := Vector3.ZERO
var choque := Vector3.ZERO
var avaria := 0.0
var resgate := 0.0


func _ready() -> void:
	position = Expedicao.ancoragem
	Expedicao.tempo_mar = 0.0
	Expedicao.abrigar()
	Expedicao.clima(0.0, position)
	if Expedicao.nivel >= 2:
		velocidade += 3.0
		impulso += 12.0


func danificar() -> void:
	if avaria <= 0.0 and resgate <= 0.0:
		Expedicao.casco -= 1
		avaria = 1.25
		if Expedicao.casco == 0:
			resgate = 2.4


func _physics_process(delta: float) -> void:
	Expedicao.clima(delta, position)
	avaria -= delta
	var direcao := Input.get_vector("oeste", "leste", "norte", "sul")
	var eixo := Vector3(direcao.x, 0.0, direcao.y)
	var corrente := Expedicao.deriva(position)
	var limite := velocidade
	if Expedicao.casco <= 2:
		limite *= 0.78
	var alvo := eixo * limite + corrente
	if eixo.length_squared() < 0.01:
		alvo = corrente * 0.32
		if position.distance_to(Expedicao.ancoragem) < 2.8:
			alvo = Vector3.ZERO
	else:
		rumo = atan2(-eixo.x, -eixo.z)
		lancha.rotation.y = rumo
	var forca := impulso * (1.0 - 0.23 * Expedicao.temporal)
	marcha = marcha.move_toward(alvo, forca * delta)
	choque = choque.move_toward(Vector3.ZERO, 12.0 * delta)
	if resgate > 0.0:
		marcha = Vector3.ZERO
		choque = Vector3.ZERO
		resgate -= delta
		if resgate <= 0.0:
			position = Expedicao.ancoragem
			Expedicao.resgates += 1
			Expedicao.casco = 5
			Expedicao.escudos = 2
			if Expedicao.madeira > 0:
				Expedicao.madeira -= 1
	velocity = marcha + choque
	move_and_slide()
