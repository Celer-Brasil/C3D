@tool
extends Resource
## Selecao no plano da sala. O chamador mantem um dicionario por jogador.
## Metade do campo de interacao, a partir da direcao do personagem.
@export_range(0,180,1,"degrees") var half_angle := 105.0
## Distancia para sinalizar uma saida antes de chegar ao batente.
@export_range(0,5,0.05,"suffix:m") var notice := 1.9
## Alcance para examinar objetos dinamicos sem marcador.
@export_range(0,3,0.05,"suffix:m") var inspect := 0.8


func problems() -> PackedStringArray:
	if not is_finite(half_angle) or half_angle < 0.0 or half_angle > 180.0:
		return ["Half Angle deve ficar entre 0 e 180 graus."]
	if not is_finite(notice) or notice < 0.0 or not is_finite(inspect) or inspect < 0.0:
		return ["Confira as distancias Notice e Inspect."]
	return []


func begin(s: Dictionary, yaw: float) -> void:
	s.forward = cos(yaw)
	s.side = sin(yaw)
	s.limit = cos(deg_to_rad(half_angle))
	s.selected = -1
	s.distance = -1.0
	s.priority = -12
	s.exit_index = -1
	s.exit_distance = notice*notice


## O indice identifica um candidato do chamador, sem alocar listas por quadro.
func offer(s: Dictionary, index: int, dx: float, dy: float, reach: float, free: float, priority: int, door: bool) -> void:
	var d := dx*dx + dy*dy
	if door and d <= s.exit_distance:
		s.exit_index = index
		s.exit_distance = d
	if reach <= 0.0 or d > reach*reach or priority < s.priority:
		return
	if priority == s.priority and d >= s.distance:
		return
	if d > free*free and dx*s.forward + dy*s.side < s.limit*sqrt(d) - 0.000001:
		return
	s.selected = index
	s.distance = d
	s.priority = priority


func inspect_object(s: Dictionary, index: int, dx: float, dy: float) -> void:
	offer(s,index,dx,dy,inspect,0.75,-11,false)
