extends CharacterBody3D

@export var lado := 1.0
@export var velocidade := 2.6
@onready var barco: CharacterBody3D = $"../Barco"
@onready var casco: MeshInstance3D = $Casco
var grafo := AStar3D.new()
var rota := PackedVector3Array()
var passo := 0
var destino := -1
var patrulha := 3
var perseguindo := false
var atordoada := 0.0
var giro := 0.0


func _ready() -> void:
	# Cada sentinela defende metade do mapa. As arestas seguem os canais livres.
	for i in 6:
		var x := lado * i * 8.0
		grafo.add_point(i, Vector3(x, 0.075, -7.0))
		grafo.add_point(i + 6, Vector3(x, 0.075, 7.0))
		grafo.add_point(i + 12, Vector3(x, 0.075, 23.0))
		grafo.add_point(i + 18, Vector3(x, 0.075, -23.0))
		grafo.add_point(i + 24, Vector3(x, 0.075, -39.0))
		grafo.connect_points(i, i + 6)
		grafo.connect_points(i + 6, i + 12)
		grafo.connect_points(i, i + 18)
		grafo.connect_points(i + 18, i + 24)
		if i > 0:
			grafo.connect_points(i - 1, i)
			grafo.connect_points(i + 5, i + 6)
			grafo.connect_points(i + 11, i + 12)
			grafo.connect_points(i + 17, i + 18)
			grafo.connect_points(i + 23, i + 24)


func navegar(alvo: int) -> void:
	if destino != alvo:
		destino = alvo
		rota = grafo.get_point_path(grafo.get_closest_point(position), destino)
		passo = 0
	if passo < rota.size() and position.distance_to(rota[passo]) < 0.25:
		passo += 1


func _physics_process(delta: float) -> void:
	var p := barco.global_position
	var distancia := position.distance_to(p)
	atordoada = maxf(0.0, atordoada - delta)
	if distancia > 23.0 or p.x * lado < 2.0:
		perseguindo = false
	elif distancia < 15.0 and p.x * lado > 3.0:
		perseguindo = true
	var alvo := patrulha
	var ritmo := velocidade
	if perseguindo:
		alvo = grafo.get_closest_point(p)
		ritmo = 4.7
	navegar(alvo)
	var proximo := position
	if passo < rota.size():
		proximo = rota[passo]
	if passo >= rota.size():
		if perseguindo:
			proximo = Vector3(p.x, 0.075, p.z)
		else:
			if patrulha == 3:
				patrulha = 9
			elif patrulha == 9:
				patrulha = 7
			elif patrulha == 7:
				patrulha = 1
			else:
				patrulha = 3
	if perseguindo and distancia < 5.0:
		proximo = Vector3(p.x, 0.075, p.z)
		ritmo = 6.2
	if atordoada > 3.5:
		proximo = position + Vector3(position.x - p.x, 0.0, position.z - p.z)
		ritmo = 7.0
		destino = -1
	elif atordoada > 0.0:
		ritmo = 0.0
	giro += delta * ritmo
	casco.rotation.y = giro
	velocity = position.direction_to(proximo) * ritmo
	move_and_slide()
