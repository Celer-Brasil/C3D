extends CharacterBody3D

@export var lado := 1.0
@onready var barco = $"../Barco"
@onready var vela: MeshInstance3D = $Vela
@onready var bala = $"../Bala"
var casco := 2
var patrulha := 0.0
var afundando := 0.0
var recuo := 0.0
var resposta := 1.9
var alvo := Vector3.ZERO
var disparo := false
var seguro := true
var marcha := Vector3.ZERO
var choque := Vector3.ZERO
var grafo := AStar3D.new()
var rota := PackedVector3Array()
var passo := 0
var destino := -1
var ronda := 0
var rever := 0.0
var atolado := 0.0
var amostra := Vector3.ZERO
var perseguindo := false
var tatica := 0
var trechos := 0
var rumo := Vector3.ZERO


func _ready() -> void:
	resposta += (1.0 - lado) * 0.14
	if (lado == 0.0 and Expedicao.derrotou_norte) or (lado > 0.0 and Expedicao.derrotou_leste) or (lado < 0.0 and Expedicao.derrotou_oeste):
		casco = 0
		afundando = 2.0
		visible = false
	# Cruzamentos no meio dos canais, a quatro metros dos centros das ilhas.
	for i in 6:
		var x := i * 16.0 - 40.0
		grafo.add_point(i, Vector3(x, 0.058, -40.0))
		grafo.add_point(i + 6, Vector3(x, 0.058, -24.0))
		grafo.add_point(i + 12, Vector3(x, 0.058, -8.0))
		grafo.add_point(i + 18, Vector3(x, 0.058, 8.0))
		grafo.add_point(i + 24, Vector3(x, 0.058, 24.0))
		grafo.connect_points(i, i + 6)
		grafo.connect_points(i + 6, i + 12)
		grafo.connect_points(i + 12, i + 18)
		grafo.connect_points(i + 18, i + 24)
		if i > 0:
			grafo.connect_points(i - 1, i)
			grafo.connect_points(i + 5, i + 6)
			grafo.connect_points(i + 11, i + 12)
			grafo.connect_points(i + 17, i + 18)
			grafo.connect_points(i + 23, i + 24)


func atingir() -> void:
	if casco > 0:
		casco -= 1
		recuo = 0.28
		if casco == 0:
			disparo = false
			if lado < 0.0:
				Expedicao.derrotou_oeste = true
			elif lado > 0.0:
				Expedicao.derrotou_leste = true
			else:
				Expedicao.derrotou_norte = true
			Expedicao.ferro += 1


func seguir(fim: int, delta: float) -> void:
	rever -= delta
	if rever <= 0.0:
		rever = 0.55
		if position.distance_to(amostra) < 0.32:
			atolado = 0.7
			destino = -1
		amostra = position
	if destino != fim:
		destino = fim
		rota = grafo.get_point_path(grafo.get_closest_point(position), destino)
		passo = 0
	if passo < rota.size() and position.distance_to(rota[passo]) < 0.95:
		passo += 1
		trechos += 1
	if passo < rota.size():
		rumo = rota[passo]
	else:
		rumo = position


func sentinela() -> int:
	if lado == 0.0:
		if ronda == 0:
			return 8
		return 9
	if lado > 0.0:
		if ronda == 0:
			return 16
		return 22
	if ronda == 0:
		return 13
	return 19


func manobra(p: Vector3, delta: float) -> void:
	var d := position.distance_to(p)
	if seguro or d > 26.0:
		perseguindo = false
	elif d < 17.0:
		perseguindo = true
	if not perseguindo:
		tatica = 0
		seguir(sentinela(), delta)
		if passo >= rota.size():
			ronda = 1 - ronda
		return
	var futuro: Vector3 = p + barco.marcha * 0.52
	if d > 12.0:
		tatica = 1
		seguir(grafo.get_closest_point(futuro), delta)
		if passo < rota.size():
			return
	destino = -1
	# O interceptador cruza a proa. Os alas abrem fogo pelos dois bordos.
	var afastamento := 4.45
	if casco == 1:
		afastamento = 6.35
	var arco := patrulha * 0.85
	var alvo_local := Vector3(futuro.x + lado * afastamento, 0.058, futuro.z - 2.5 + sin(arco))
	tatica = 2
	if lado == 0.0:
		alvo_local = Vector3(futuro.x + sin(arco) * 1.65, 0.058, futuro.z - afastamento)
	if recuo > 0.0 or d < 2.85:
		tatica = 3
		rumo = position + Vector3(position.x - p.x, 0.0, position.z - p.z)
		return
	if bala.tempo > 0.0 and bala.global_position.distance_to(position) < 4.5:
		# Desviar apenas de um tiro que ainda esta se aproximando.
		var linha: Vector3 = position - bala.global_position
		if linha.dot(bala.direcao) > 0.0:
			tatica = 4
			var fuga := Vector3(-bala.direcao.z, 0.0, bala.direcao.x)
			if fuga.dot(linha) < 0.0:
				fuga = -fuga
			rumo = position + fuga
			return
	rumo = alvo_local


func _physics_process(delta: float) -> void:
	patrulha += delta
	recuo -= delta
	atolado -= delta
	if casco <= 0:
		afundando += delta
		velocity = Vector3.ZERO
		marcha = Vector3.ZERO
		vela.rotation.y = afundando * 5.0
		if afundando >= 0.58:
			visible = false
	else:
		var p: Vector3 = barco.global_position
		manobra(p, delta)
		var distancia: float = p.distance_to(position)
		if seguro or distancia >= 10.0:
			resposta = 1.9 + (1.0 - lado) * 0.14
		else:
			resposta -= delta
			if resposta > 0.72:
				alvo = p + barco.marcha * (0.48 + distancia * 0.048)
			if resposta <= 0.0:
				disparo = true
				resposta = 3.2 - lado * 0.17 + Expedicao.temporal * 0.36
		var ritmo := 2.7
		if tatica == 1:
			ritmo = 5.4
		elif tatica == 3 or tatica == 4:
			ritmo = 4.3
		var eixo := Vector3(rumo.x - position.x, 0.0, rumo.z - position.z)
		if atolado > 0.0:
			eixo = Vector3(-eixo.z, 0.0, eixo.x)
		var alvo_vel := eixo.normalized() * minf(ritmo, eixo.length() * 2.0)
		marcha = marcha.move_toward(alvo_vel + Expedicao.deriva(position), 10.0 * delta)
		choque = choque.move_toward(Vector3.ZERO, 13.0 * delta)
		velocity = marcha + choque
		if tatica == 0 or tatica == 1:
			vela.rotation.y = atan2(-marcha.x, -marcha.z)
		else:
			vela.rotation.y = atan2(position.x - p.x, position.z - p.z)
	move_and_slide()
