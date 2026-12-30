extends MeshInstance3D

var origem := Vector3.ZERO
var direcao := Vector3.ZERO
var rajada := Vector3.ZERO
var tempo := 0.0
var duracao := 0.0
var elevacao := 0.0


func disparar(de: Vector3, para: Vector3, velocidade: float, segundos: float) -> void:
	var eixo := Vector3(para.x - de.x, 0.0, para.z - de.z).normalized()
	var lateral := Vector3(-eixo.z, 0.0, eixo.x)
	var balanco := Expedicao.onda(de + lateral * 0.4) - Expedicao.onda(de - lateral * 0.4)
	elevacao = Expedicao.onda(de + eixo * 0.55) - Expedicao.onda(de - eixo * 0.55)
	origem = Vector3(de.x, 0.63 + Expedicao.onda(de), de.z)
	position = origem
	direcao = (eixo + lateral * (balanco * 0.29)).normalized() * velocidade
	rajada = Expedicao.vento
	duracao = segundos
	tempo = segundos


func acertou(p: Vector3) -> bool:
	return tempo > 0.0 and p.distance_to(global_position) < 1.08


func _process(delta: float) -> void:
	if tempo > 0.0:
		tempo = maxf(0.0, tempo - delta)
		var t := duracao - tempo
		var altura := (2.15 + elevacao * 4.0) * t - 3.45 * t * t
		position = origem + direcao * t + rajada * (1.35 * t * t) + Vector3(0.0, altura, 0.0)
		if position.y <= Expedicao.onda(position):
			tempo = 0.0
		rotation.y = atan2(-direcao.x, -direcao.z)
	visible = tempo > 0.0
