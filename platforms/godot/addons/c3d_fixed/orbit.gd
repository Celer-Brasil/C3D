extends RefCounted
## Orbita para inspecao em viewport. Pontos locais ou absolutos [id, x, y].
## posicao() devolve coordenadas no sistema da C3D, com Z para cima.
var largura := 1.0
var altura := 1.0
var azimute := -90.0
var inclinacao := 0.0
var distancia := 1.0
var alvo := 0.0
var perto := 0.0
var longe := 1.0
var minimo := -85.0
var velocidade := 0.0
var ganho := 1.0
var espera := 350
var anterior := []
var origem := []
var intervalo := 0.0
var duracao := 0.0
var arraste := false
var ativou := false


func iniciar(w: int, h: int, foco: float, angulo: float, piso: float, raio: float, a: float, b: float, giro: float, sensibilidade: float, ms: int) -> void:
	largura = float(w)
	altura = float(h)
	azimute = -90.0
	inclinacao = angulo
	alvo = foco
	minimo = piso
	perto = a
	longe = b
	distancia = raio
	velocidade = giro
	ganho = sensibilidade
	espera = ms
	anterior = []
	origem = []
	intervalo = 0.0
	duracao = 0.0
	arraste = false
	ativou = false


func zoom(fator: float) -> void:
	distancia = maxf(perto,minf(longe,distancia*fator))


func atualizar(pontos: Array, ms: float) -> bool:
	var segurar := false
	var n := mini(2,pontos.size())
	var mesmo: bool = anterior.size()==n and n>0 and pontos[0][0]==anterior[0][0] and (n==1 or pontos[1][0]==anterior[1][0])
	if n==0:
		if anterior.size()==0:
			azimute += velocidade*ms/1000.0
	elif n==2:
		arraste = true
		var dx: float = pontos[0][1]-pontos[1][1]
		var dy: float = pontos[0][2]-pontos[1][2]
		var d := sqrt(dx*dx+dy*dy)
		if mesmo and intervalo>=8.0 and d>=8.0:
			zoom(intervalo/d)
		intervalo = d
	elif not mesmo:
		origem = pontos[0]
		arraste = anterior.size()>0
		duracao = 0.0
		ativou = false
	else:
		duracao += ms
		var u: float = pontos[0][1]-origem[1]
		var v: float = pontos[0][2]-origem[2]
		if u*u+v*v>64:
			arraste = true
		if arraste:
			azimute -= (pontos[0][1]-anterior[0][1])*180.0*ganho/largura
			inclinacao += (pontos[0][2]-anterior[0][2])*120.0*ganho/altura
		elif not ativou and duracao>=espera:
			ativou = true
			segurar = true
	anterior = pontos
	azimute -= int(azimute/360.0)*360.0
	inclinacao = maxf(minimo,minf(85.0,inclinacao))
	return segurar


func posicao() -> Array:
	var rad := 0.017453292519943295
	var raio := distancia*cos(inclinacao*rad)
	return [cos(azimute*rad)*raio,sin(azimute*rad)*raio,alvo+sin(inclinacao*rad)*distancia]
