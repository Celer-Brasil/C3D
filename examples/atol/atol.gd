extends Node3D

const PORTO := Vector3(0.0, 0.42, 1.25)
@onready var barco = $Barco
@onready var sol: MeshInstance3D = $Sol/Cristal
@onready var lua: MeshInstance3D = $Lua/Cristal
@onready var mar: MeshInstance3D = $Mar/Cristal
@onready var brisa: MeshInstance3D = $Brisa/Cristal
@onready var nuvem: MeshInstance3D = $Nuvem/Cristal
@onready var leste = $MinaLeste
@onready var oeste = $MinaOeste
@onready var total: Label = $HUD/Total
@onready var bussola: Label = $HUD/Bussola
@onready var ponto_sol: ColorRect = $HUD/PontoSol
@onready var ponto_lua: ColorRect = $HUD/PontoLua
@onready var ponto_mar: ColorRect = $HUD/PontoMar
@onready var ponto_brisa: ColorRect = $HUD/PontoBrisa
@onready var ponto_nuvem: ColorRect = $HUD/PontoNuvem
@onready var base: ColorRect = $HUD/Base
@onready var eu: ColorRect = $HUD/Eu
@onready var perigo_leste: ColorRect = $HUD/PerigoLeste
@onready var perigo_oeste: ColorRect = $HUD/PerigoOeste
@onready var escudo_0: ColorRect = $HUD/Escudo0
@onready var escudo_1: ColorRect = $HUD/Escudo1
@onready var escudo_2: ColorRect = $HUD/Escudo2
@onready var acao: Label = $HUD/Acao
@onready var classe: Label = $HUD/Classe
@onready var carga: Label = $HUD/Carga
@onready var boreste = $CorsarioLeste
@onready var bombordo = $CorsarioOeste
@onready var proa = $CorsarioNorte
@onready var vela_norte: ColorRect = $HUD/VelaNorte
@onready var brasa_oeste = $BrasaOeste
@onready var brasa_norte = $BrasaNorte
@onready var bala = $Bala
@onready var brasa = $Brasa
@onready var combate: Label = $HUD/Combate
@onready var vela_leste: ColorRect = $HUD/VelaLeste
@onready var vela_oeste: ColorRect = $HUD/VelaOeste
@onready var casco_hud: Label = $HUD/Casco
@onready var tempo_hud: Label = $HUD/Tempo
@onready var vento_hud: Label = $HUD/Vento
var recarga := 0.0
var mira := 0
var premio := 0.0
var protecao := 0.0
var pulso := 0.0
var achados := 0


func _ready() -> void:
	achados = Expedicao.cristais
	sol.visible = not Expedicao.sol
	ponto_sol.visible = not Expedicao.sol
	lua.visible = not Expedicao.lua
	ponto_lua.visible = not Expedicao.lua
	mar.visible = not Expedicao.mar
	ponto_mar.visible = not Expedicao.mar
	brisa.visible = not Expedicao.brisa
	ponto_brisa.visible = not Expedicao.brisa
	nuvem.visible = not Expedicao.nuvem
	ponto_nuvem.visible = not Expedicao.nuvem
	atualizar_placa()
	if Expedicao.nivel == 2:
		classe.text = "Turbo  II"
	elif Expedicao.nivel == 3:
		classe.text = "Pulso  III"


func coletar() -> void:
	achados += 1
	Expedicao.cristais = achados
	atualizar_placa()


func atualizar_placa() -> void:
	if achados == 0:
		total.text = "0 / 5"
	elif achados == 1:
		total.text = "1 / 5"
	elif achados == 2:
		total.text = "2 / 5"
	elif achados == 3:
		total.text = "3 / 5"
	elif achados == 4:
		total.text = "4 / 5"
	else:
		total.text = "5 / 5"
		base.show()


func no_sol(_corpo: Node3D) -> void:
	if sol.visible:
		Expedicao.sol = true
		sol.hide()
		ponto_sol.hide()
		coletar()


func na_lua(_corpo: Node3D) -> void:
	if lua.visible:
		Expedicao.lua = true
		lua.hide()
		ponto_lua.hide()
		coletar()


func no_mar(_corpo: Node3D) -> void:
	if mar.visible:
		Expedicao.mar = true
		mar.hide()
		ponto_mar.hide()
		coletar()


func na_brisa(_corpo: Node3D) -> void:
	if brisa.visible:
		Expedicao.brisa = true
		brisa.hide()
		ponto_brisa.hide()
		coletar()


func na_nuvem(_corpo: Node3D) -> void:
	if nuvem.visible:
		Expedicao.nuvem = true
		nuvem.hide()
		ponto_nuvem.hide()
		coletar()


func mapa(p: Vector3) -> Vector2:
	return Vector2(914.0 + p.x * 1.6, 489.0 + p.z * 1.6)


func porto_proximo(p: Vector3) -> int:
	if p.distance_to(PORTO) < 3.0:
		return 1
	if p.distance_to(Vector3(-32.0, 0.42, -4.0)) < 3.0:
		return 2
	if p.distance_to(Vector3(40.0, 0.42, 33.0)) < 3.0:
		return 3
	return 0


func comando(p: Vector3) -> void:
	if barco.resgate > 0.0:
		acao.text = "Reboque ao ultimo cais"
		return
	var ilha := porto_proximo(p)
	if ilha == 1:
		acao.text = "Desembarcar  /  Farol"
	elif ilha == 2:
		acao.text = "Desembarcar  /  Bosque"
	elif ilha == 3:
		acao.text = "Desembarcar  /  Pedreira"
	elif mira > 0:
		if recarga > 0.0:
			acao.text = "Recarregando canhao"
		else:
			acao.text = "Disparar canhao"
	elif Expedicao.nivel == 3:
		if pulso > 5.0:
			acao.text = "Pulso ativado!"
		elif pulso > 0.0:
			acao.text = "Recarregando pulso"
		else:
			acao.text = "Pulso  /  repelir minas"
	elif leste.perseguindo or oeste.perseguindo:
		acao.text = "Alerta  /  minas no encalço"
	else:
		acao.text = "Atracar nas boias azuis"
	if Input.is_action_just_pressed("interagir"):
		if ilha > 0:
			Expedicao.ilha = ilha
			Expedicao.ancoragem = p
			get_tree().change_scene_to_file("res://praia.tscn")
		elif mira > 0 and recarga <= 0.0:
			var alvo: Vector3 = bombordo.global_position + bombordo.marcha * 0.18
			if mira == 1:
				alvo = boreste.global_position + boreste.marcha * 0.18
			elif mira == 3:
				alvo = proa.global_position + proa.marcha * 0.18
			bala.disparar(p, alvo, 21.0, 0.65)
			recarga = 0.74 + 0.08 * Expedicao.temporal
		if ilha == 0 and Expedicao.nivel == 3 and pulso <= 0.0:
			pulso = 6.0
			protecao = 1.6
			if p.distance_to(leste.global_position) < 11.0:
				leste.atordoada = 4.0
			if p.distance_to(oeste.global_position) < 11.0:
				oeste.atordoada = 4.0


func _process(delta: float) -> void:
	var p: Vector3 = barco.global_position
	var a: Vector3 = leste.global_position
	var b: Vector3 = oeste.global_position
	eu.position = mapa(p)
	perigo_leste.position = mapa(a)
	perigo_oeste.position = mapa(b)
	pulso = maxf(0.0, pulso - delta)
	protecao = maxf(0.0, protecao - delta)
	choques(p)
	if Expedicao.descarga:
		descarga()
	batalha(p, delta)
	var perigo: bool = (p.distance_to(a) < 1.45 and leste.atordoada == 0.0) or (p.distance_to(b) < 1.45 and oeste.atordoada == 0.0)
	if Expedicao.descarga and Expedicao.atingido(p):
		perigo = true
	if brasa.acertou(p):
		brasa.tempo = 0.0
		perigo = true
	if brasa_oeste.acertou(p):
		brasa_oeste.tempo = 0.0
		perigo = true
	if brasa_norte.acertou(p):
		brasa_norte.tempo = 0.0
		perigo = true
	if perigo and protecao == 0.0 and porto_proximo(p) == 0 and barco.resgate <= 0.0:
		if Expedicao.escudos > 0:
			Expedicao.escudos -= 1
		else:
			barco.danificar()
		Expedicao.impactos += 1
		protecao = 2.5
	escudo_2.visible = Expedicao.escudos >= 3
	escudo_1.visible = Expedicao.escudos >= 2
	escudo_0.visible = Expedicao.escudos >= 1
	carga.text = str(Expedicao.madeira)
	if achados == 5 and p.distance_to(PORTO) < 1.6:
		Expedicao.entregue = true
	if Expedicao.entregue:
		if Expedicao.nivel == 3:
			bussola.text = "Mestre do Atol!"
		elif Expedicao.impactos == 0:
			bussola.text = "Rota perfeita!"
		elif Expedicao.escudos > 0:
			bussola.text = "Carga entregue!"
		else:
			bussola.text = "Por um triz!"
	elif protecao > 1.6:
		bussola.text = "Impacto!"
	elif achados == 5:
		bussola.text = "Volte ao porto"
	else:
		orientar(p)
	comando(p)
	Expedicao.descarga = false
	painel()


func orientar(p: Vector3) -> void:
	var alvo := Vector3(200.0, 0.0, 200.0)
	if sol.visible:
		alvo = sol.global_position
	if lua.visible and p.distance_to(lua.global_position) < p.distance_to(alvo):
		alvo = lua.global_position
	if mar.visible and p.distance_to(mar.global_position) < p.distance_to(alvo):
		alvo = mar.global_position
	if brisa.visible and p.distance_to(brisa.global_position) < p.distance_to(alvo):
		alvo = brisa.global_position
	if nuvem.visible and p.distance_to(nuvem.global_position) < p.distance_to(alvo):
		alvo = nuvem.global_position
	var d := alvo - p
	if absf(d.x) > absf(d.z):
		if d.x > 0:
			bussola.text = "Cristal a leste"
		else:
			bussola.text = "Cristal a oeste"
	elif d.z > 0:
		bussola.text = "Cristal ao sul"
	else:
		bussola.text = "Cristal ao norte"

func descarga() -> void:
	var antes := Expedicao.ferro
	if Expedicao.atingido(boreste.global_position):
		boreste.atingir()
		boreste.resposta = 2.0
		boreste.disparo = false
	if Expedicao.atingido(bombordo.global_position):
		bombordo.atingir()
		bombordo.resposta = 2.0
		bombordo.disparo = false
	if Expedicao.atingido(proa.global_position):
		proa.atingir()
		proa.resposta = 2.0
		proa.disparo = false
	if Expedicao.atingido(leste.global_position):
		leste.atordoada = 4.0
	if Expedicao.atingido(oeste.global_position):
		oeste.atordoada = 4.0
	if Expedicao.ferro > antes:
		premio = 1.4


func batalha(p: Vector3, delta: float) -> void:
	var a: Vector3 = boreste.global_position
	var b: Vector3 = bombordo.global_position
	var c: Vector3 = proa.global_position
	vela_norte.visible = proa.casco > 0
	vela_norte.position = mapa(c)
	vela_leste.visible = boreste.casco > 0
	vela_oeste.visible = bombordo.casco > 0
	vela_leste.position = mapa(a)
	vela_oeste.position = mapa(b)
	recarga -= delta
	premio -= delta
	if bala.tempo > 0.0:
		var antes := Expedicao.ferro
		var impacto: Vector3 = bala.global_position
		if boreste.casco > 0 and impacto.distance_to(a) < 1.55:
			boreste.atingir()
			bala.tempo = 0.0
		elif bombordo.casco > 0 and impacto.distance_to(b) < 1.55:
			bombordo.atingir()
			bala.tempo = 0.0
		elif proa.casco > 0 and impacto.distance_to(c) < 1.55:
			proa.atingir()
			bala.tempo = 0.0
		if Expedicao.ferro > antes:
			premio = 1.4
	mira = 0
	var alcance := 10.0
	var seguro: bool = porto_proximo(p) > 0 or barco.resgate > 0.0
	var aviso := false
	var vivos := 0
	boreste.seguro = seguro
	if boreste.casco > 0:
		vivos += 1
		if p.distance_to(a) < alcance:
			mira = 1
			alcance = p.distance_to(a)
		aviso = aviso or boreste.resposta < 0.72
		if boreste.disparo:
			boreste.disparo = false
			brasa.disparar(a, boreste.alvo, 11.0, 1.1)
	bombordo.seguro = seguro
	if bombordo.casco > 0:
		vivos += 1
		if p.distance_to(b) < alcance:
			mira = 2
			alcance = p.distance_to(b)
		aviso = aviso or bombordo.resposta < 0.72
		if bombordo.disparo:
			bombordo.disparo = false
			brasa_oeste.disparar(b, bombordo.alvo, 11.0, 1.1)
	proa.seguro = seguro
	if proa.casco > 0:
		vivos += 1
		if p.distance_to(c) < alcance:
			mira = 3
		aviso = aviso or proa.resposta < 0.72
		if proa.disparo:
			proa.disparo = false
			brasa_norte.disparar(c, proa.alvo, 11.0, 1.1)
	if barco.resgate > 0.0:
		combate.text = "Naufragio!"
	elif barco.avaria > 0.0:
		combate.text = "Casco avariado!"
	elif Expedicao.aviso_raio > 0.0 and not seguro:
		combate.text = "Raio! Desvie!"
	elif aviso and not seguro:
		combate.text = "Desvie!"
	elif premio > 0.0:
		combate.text = "Saque  +1 ferro"
	elif vivos == 0:
		combate.text = "Mar livre!"
	elif vivos == 1:
		combate.text = "Corsarios  1"
	elif vivos == 2:
		combate.text = "Corsarios  2"
	else:
		combate.text = "Corsarios  3"


func painel() -> void:
	casco_hud.text = str(Expedicao.casco)
	if Expedicao.temporal > 0.48:
		tempo_hud.text = "Temporal"
	elif Expedicao.temporal > 0.08:
		tempo_hud.text = "Rajadas"
	else:
		tempo_hud.text = "Brisa"
	var v := Expedicao.vento
	if absf(v.x) > absf(v.z):
		if v.x > 0.0:
			vento_hud.text = "Leste"
		else:
			vento_hud.text = "Oeste"
	elif v.z > 0.0:
		vento_hud.text = "Sul"
	else:
		vento_hud.text = "Norte"


func impulso(a: Vector3, b: Vector3, va: Vector3, vb: Vector3) -> Vector3:
	var normal := Vector3(a.x - b.x, 0.0, a.z - b.z)
	var d := normal.length()
	if d >= 1.83:
		return Vector3.ZERO
	if d < 0.001:
		normal = Vector3(1.0, 0.0, 0.0)
	else:
		normal = normal.normalized()
	var entrada := (vb - va).dot(normal)
	if entrada < 0.0:
		return Vector3.ZERO
	return normal * clampf(1.9 + 0.82 * entrada + (1.83 - d) * 2.4, 1.9, 11.0)


func choques(p: Vector3) -> void:
	var a: Vector3 = boreste.global_position
	var b: Vector3 = bombordo.global_position
	var c: Vector3 = proa.global_position
	var empurrao := Vector3.ZERO
	if boreste.casco > 0 and bombordo.casco > 0 and a.distance_squared_to(b) < 3.36:
		empurrao = impulso(a, b, boreste.marcha + boreste.choque, bombordo.marcha + bombordo.choque)
		boreste.choque += empurrao
		bombordo.choque -= empurrao
	if boreste.casco > 0 and proa.casco > 0 and a.distance_squared_to(c) < 3.36:
		empurrao = impulso(a, c, boreste.marcha + boreste.choque, proa.marcha + proa.choque)
		boreste.choque += empurrao
		proa.choque -= empurrao
	if bombordo.casco > 0 and proa.casco > 0 and b.distance_squared_to(c) < 3.36:
		empurrao = impulso(b, c, bombordo.marcha + bombordo.choque, proa.marcha + proa.choque)
		bombordo.choque += empurrao
		proa.choque -= empurrao
	if porto_proximo(p) > 0 or barco.resgate > 0.0:
		return
	if boreste.casco > 0 and p.distance_squared_to(a) < 3.6:
		empurrao = impulso(p, a, barco.marcha + barco.choque, boreste.marcha + boreste.choque)
		barco.choque += empurrao
		boreste.choque -= empurrao
		if empurrao.length() > 4.9 and barco.avaria <= 0.0:
			Expedicao.abalroamentos += 1
			Expedicao.impactos += 1
			barco.danificar()
			boreste.atingir()
	if bombordo.casco > 0 and p.distance_squared_to(b) < 3.6:
		empurrao = impulso(p, b, barco.marcha + barco.choque, bombordo.marcha + bombordo.choque)
		barco.choque += empurrao
		bombordo.choque -= empurrao
		if empurrao.length() > 4.9 and barco.avaria <= 0.0:
			Expedicao.abalroamentos += 1
			Expedicao.impactos += 1
			barco.danificar()
			bombordo.atingir()
	if proa.casco > 0 and p.distance_squared_to(c) < 3.6:
		empurrao = impulso(p, c, barco.marcha + barco.choque, proa.marcha + proa.choque)
		barco.choque += empurrao
		proa.choque -= empurrao
		if empurrao.length() > 4.9 and barco.avaria <= 0.0:
			Expedicao.abalroamentos += 1
			Expedicao.impactos += 1
			barco.danificar()
			proa.atingir()
