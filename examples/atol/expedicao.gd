extends Node

# Carga e estado da viagem. A troca de cena nao reinicia a expedicao.
var madeira := 0
var pedra := 0
var ferro := 0
var machado := false
var picareta := false
var nivel := 1
var ilha := 0
var ancoragem := Vector3(0.0, 0.42, 1.25)
var sol := false
var lua := false
var mar := false
var brisa := false
var nuvem := false
var cristais := 0
var escudos := 3
var impactos := 0
var derrotou_leste := false
var derrotou_oeste := false
var derrotou_norte := false
var entregue := false
# O dia segue durante desembarques. A fase das ondas e local a cada travessia.
var hora := 0.0
var alvo_raio := Vector3.ZERO
var aviso_raio := 0.0
var descarga := false
var idade_raio := 8.0
var tempo_mar := 0.0
var temporal := 0.0
var vento := Vector3.ZERO
var casco := 5
var abalroamentos := 0
var resgates := 0


func construir() -> void:
	if not machado:
		if madeira >= 2 and pedra >= 1:
			madeira -= 2
			pedra -= 1
			machado = true
	elif not picareta:
		if madeira >= 1 and pedra >= 2:
			madeira -= 1
			pedra -= 2
			picareta = true
	elif nivel == 1:
		if madeira >= 4 and pedra >= 3:
			madeira -= 4
			pedra -= 3
			nivel = 2
	elif nivel == 2 and ferro >= 2 and madeira >= 3:
		madeira -= 3
		ferro -= 2
		nivel = 3
		escudos = 3


func abrigar() -> void:
	aviso_raio = 0.0
	idade_raio = 8.0
	descarga = false


func atingido(p: Vector3) -> bool:
	var d := Vector3(p.x - alvo_raio.x, 0.0, p.z - alvo_raio.z)
	return d.length_squared() <= 4.0


func clima(delta: float, p: Vector3) -> void:
	hora += delta
	if hora >= 40.0:
		hora -= 40.0
	idade_raio += delta
	tempo_mar += delta
	if tempo_mar >= 628.31853:
		tempo_mar -= 628.31853
	temporal = clampf(0.55 - 1.45 * cos(tempo_mar * 0.4), 0.0, 1.0)
	# Fixar o alvo no mundo. Sair do circulo antes do fim evita a descarga.
	if aviso_raio > 0.0:
		aviso_raio = maxf(0.0, aviso_raio - delta)
		if aviso_raio == 0.0:
			idade_raio = 0.0
			descarga = true
	elif temporal > 0.58 and idade_raio > 2.8:
		aviso_raio = 1.15
		alvo_raio = p
	var rajada := 0.55 + temporal * (1.55 + 0.55 * sin(tempo_mar * 3.7))
	vento = Vector3(cos(tempo_mar * 1.1), 0.0, sin(tempo_mar * 1.1)) * rajada


func onda(p: Vector3) -> float:
	var a := -2.43 * p.z - 0.87 * p.x - 2.2 * tempo_mar
	var b := -4.14 * p.z + 2.9 * p.x - 3.1 * tempo_mar
	var c := -7.62 * p.z - 3.3 * p.x + 3.7 * tempo_mar
	return (0.096 * sin(a) + 0.048 * sin(b) + 0.016 * sin(c)) * (1.0 + 0.83 * temporal) - 0.025


func deriva(p: Vector3) -> Vector3:
	# Acelerar ladeira abaixo. A media espacial filtra as ondulacoes curtas.
	var x := Vector3(0.39, 0.0, 0.0)
	var z := Vector3(0.0, 0.0, 0.39)
	var queda := Vector3(onda(p - x) - onda(p + x), 0.0, onda(p - z) - onda(p + z))
	return vento * 0.29 + queda * 1.35
