extends Node3D

@onready var jogador: CharacterBody3D = $Marujo
@onready var lenha: MeshInstance3D = $Lenha
@onready var seixos: MeshInstance3D = $Seixos
@onready var bosque: MeshInstance3D = $Bosque
@onready var rocha: MeshInstance3D = $Rocha
@onready var farol: MeshInstance3D = $Farol
@onready var cabana: MeshInstance3D = $Cabana
@onready var jazida: MeshInstance3D = $Jazida
@onready var oficina: MeshInstance3D = $Oficina
@onready var oeste = $SiriOeste
@onready var leste = $SiriLeste
@onready var alerta: Label = $HUD/Alerta
@onready var local: Label = $HUD/Local
@onready var madeira: Label = $HUD/Madeira
@onready var pedra: Label = $HUD/Pedra
@onready var ferro: Label = $HUD/Ferro
@onready var acao: Label = $HUD/Acao
@onready var receita: Label = $HUD/Receita
@onready var dica: Label = $HUD/Dica
var t_lenha := 0.0
var t_seixos := 0.0
var t_bosque := 0.0
var t_rocha := 0.0
var golpe := 0.0
var imune := 0.0
var aviso := 0.0


func _ready() -> void:
	Expedicao.abrigar()
	farol.visible = Expedicao.ilha == 1
	cabana.visible = Expedicao.ilha == 2
	jazida.visible = Expedicao.ilha == 3
	if Expedicao.ilha == 2:
		local.text = "Bosque"
	elif Expedicao.ilha == 3:
		local.text = "Pedreira"
	Expedicao.escudos = 3
	Expedicao.casco = 5


func painel() -> void:
	if Expedicao.aviso_raio > 0.0:
		alerta.text = "Raio!"
	elif imune > 0.9:
		alerta.text = "Impacto!"
	elif oeste.fase == 1 or leste.fase == 1:
		alerta.text = "Desvie!"
	else:
		if Expedicao.escudos == 3:
			alerta.text = "Escudo 3"
		elif Expedicao.escudos == 2:
			alerta.text = "Escudo 2"
		elif Expedicao.escudos == 1:
			alerta.text = "Escudo 1"
		else:
			alerta.text = "Sem escudo"
	madeira.text = str(Expedicao.madeira)
	pedra.text = str(Expedicao.pedra)
	ferro.text = str(Expedicao.ferro)
	if not Expedicao.machado:
		receita.text = "Machado   /   2 madeiras + 1 pedra"
	elif not Expedicao.picareta:
		receita.text = "Picareta   /   1 madeira + 2 pedras"
	elif Expedicao.nivel == 1:
		receita.text = "Motor II   /   4 madeiras + 3 pedras"
	elif Expedicao.nivel == 2:
		receita.text = "Pulso III   /   3 madeiras + 2 ferros"
	else:
		receita.text = "Motor II   +   Pulso III"
	if aviso <= 0.0:
		if not Expedicao.picareta:
			dica.text = "Recolha lenha e seixos nas laterais"
		elif Expedicao.nivel == 2 and Expedicao.ferro < 2:
			dica.text = "Ferro na Pedreira ao sudeste"
		else:
			dica.text = "Ferramentas equipadas automaticamente"


func fabricar() -> void:
	var antes := Expedicao.madeira
	Expedicao.construir()
	if antes == Expedicao.madeira:
		dica.text = "Faltam materiais"
	elif Expedicao.nivel == 3:
		dica.text = "Pulso instalado! Use em alto-mar"
	elif Expedicao.nivel == 2:
		dica.text = "Motor instalado! Mais velocidade"
	elif Expedicao.picareta:
		dica.text = "Picareta pronta! Minere as rochas"
	else:
		dica.text = "Machado pronto! Corte as palmeiras"
	aviso = 1.8


func interagir(p: Vector3, usar: bool) -> void:
	var perto_oeste := p.distance_to(oeste.global_position) < 1.9
	var perto_leste := p.distance_to(leste.global_position) < 1.9
	if p.z > 2.0 and absf(p.x) < 1.9:
		acao.text = "Embarcar"
		if usar:
			get_tree().change_scene_to_file("res://atol.tscn")
	elif p.distance_to(oficina.global_position) < 1.9:
		if Expedicao.nivel == 3:
			acao.text = "Oficina  /  tudo pronto"
		else:
			acao.text = "Oficina  /  fabricar"
			if usar:
				fabricar()
	elif lenha.visible and p.distance_to(lenha.global_position) < 1.7:
		acao.text = "Coletar lenha"
		if usar:
			Expedicao.madeira += 3
			t_lenha = 8.0
			golpe = 0.3
	elif seixos.visible and p.distance_to(seixos.global_position) < 1.7:
		acao.text = "Coletar pedras"
		if usar:
			Expedicao.pedra += 3
			t_seixos = 8.0
			golpe = 0.3
	elif bosque.visible and p.distance_to(bosque.global_position) < 1.8:
		if not Expedicao.machado:
			acao.text = "Requer machado"
		else:
			acao.text = "Cortar madeira"
			if usar:
				Expedicao.madeira += 8 if Expedicao.ilha == 2 else 4
				t_bosque = 10.0
				golpe = 0.4
	elif rocha.visible and p.distance_to(rocha.global_position) < 1.8:
		if not Expedicao.picareta:
			acao.text = "Requer picareta"
		else:
			if Expedicao.ilha == 3:
				acao.text = "Minerar ferro"
			else:
				acao.text = "Minerar pedra"
			if usar:
				Expedicao.pedra += 3
				if Expedicao.ilha == 3:
					Expedicao.ferro += 2
				t_rocha = 10.0
				golpe = 0.4
	elif perto_oeste or perto_leste:
		acao.text = "Repelir siri"
	else:
		acao.text = "Aproxime-se para usar"

	# Um toque para colher tambem protege o jogador durante a coleta.
	if usar:
		if perto_oeste:
			oeste.fase = 3
			oeste.tempo = 2.8 if Expedicao.machado else 1.5
			golpe = 0.3
		if perto_leste:
			leste.fase = 3
			leste.tempo = 2.8 if Expedicao.machado else 1.5
			golpe = 0.3


func _process(delta: float) -> void:
	var p := jogador.global_position
	Expedicao.clima(delta, p)
	if Expedicao.descarga:
		if Expedicao.atingido(p) and imune <= 0.0 and p.distance_to(oficina.global_position) >= 1.9:
			Expedicao.escudos = maxi(0, Expedicao.escudos - 1)
			imune = 1.6
		if Expedicao.atingido(oeste.global_position):
			oeste.fase = 3
			oeste.tempo = 2.8
		if Expedicao.atingido(leste.global_position):
			leste.fase = 3
			leste.tempo = 2.8
	t_lenha -= delta
	t_seixos -= delta
	t_bosque -= delta
	t_rocha -= delta
	golpe = maxf(0.0, golpe - delta)
	aviso -= delta
	interagir(jogador.global_position, Input.is_action_just_pressed("interagir"))
	imune -= delta
	lenha.visible = t_lenha <= 0.0
	seixos.visible = t_seixos <= 0.0
	bosque.visible = t_bosque <= 0.0
	rocha.visible = t_rocha <= 0.0
	Expedicao.descarga = false
	painel()
