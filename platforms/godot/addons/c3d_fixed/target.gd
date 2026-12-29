@tool
extends Marker3D
## Centro e area de interacao na planta da sala. A altura do objeto e visual.
@export_group("Interaction")
## Distancia maxima para executar a acao.
@export_range(0.05, 5.0, 0.05, "suffix:m") var reach := 0.95:
	set(value):
		reach = value
		_changed()
## Dentro deste raio a direcao do personagem nao importa.
@export_range(0.0, 5.0, 0.05, "suffix:m") var free_radius := 0.75:
	set(value):
		free_radius = value
		_changed()
## Ajuste do centro em metros nos eixos X e -Z da sala, sem mover o modelo.
@export var offset := Vector2.ZERO:
	set(value):
		offset = value
		_changed()
## Em areas sobrepostas vence o maior valor e depois o centro mais proximo.
@export_range(-10,10) var priority := 0:
	set(value):
		priority = value
		_changed()


func _changed() -> void:
	if Engine.is_editor_hint() and is_inside_tree():
		update_configuration_warnings()
		update_gizmos()


func _get_configuration_warnings() -> PackedStringArray:
	if not is_finite(reach) or not is_finite(free_radius) or not offset.is_finite() or reach <= 0.0 or free_radius < 0.0 or free_radius > reach:
		return ["Confira o alcance e o centro. Free Radius deve ficar entre zero e Reach."]
	if priority < -10 or priority > 10:
		return ["Priority deve ficar entre -10 e 10."]
	return []


func center(origin: Vector3) -> Vector2:
	return Vector2(origin.x,-origin.z) + offset
