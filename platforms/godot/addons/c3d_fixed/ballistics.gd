@tool
extends "res://addons/c3d_fixed/canvas.gd"
## Projeteis 2D de ponto. Coordenadas em centesimos de pixel, passo fixo de 10 ms.
## Os limites de velocidade e espessura dos corpos impedem saltar uma parede.
func circular(p: Dictionary, zona: Array) -> bool:
	var dx: int = p.px-zona[0]*100
	var dy: int = p.py-zona[1]*100
	return dx*dx+dy*dy<=zona[2]*zona[2]*10000


func integrar(p: Dictionary, vento: int, gravidade: int, corpos: Array) -> int:
	p.vx = maxi(-950,mini(950,p.vx+vento))
	p.vy = mini(950,p.vy+gravidade)
	var ox: int = p.px
	var oy: int = p.py
	p.px += p.vx
	p.py += p.vy
	for b in corpos:
		if p.px<b[0] or p.px>b[2] or p.py<b[1] or p.py>b[3]:
			continue
		if not b[4]:
			return -1
		if oy<b[1] or oy>b[3]:
			p.py = b[1]-1 if oy<b[1] else b[3]+1
			p.vy = int(-p.vy*b[4]*0.01)
		elif ox<b[0] or ox>b[2]:
			p.px = b[0]-1 if ox<b[0] else b[2]+1
			p.vx = int(-p.vx*b[4]*0.01)
		else:
			return -1
		return 1
	return 0
