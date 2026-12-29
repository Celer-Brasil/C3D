@tool
class_name C3DLuzDeArea
extends Node3D
## Luz retangular exclusiva dos fundos. Ilumina no sentido do eixo -Z.
@export_custom(PROPERTY_HINT_NONE,"suffix:m") var tamanho := Vector2.ONE:
	set(value):
		tamanho = value
		update_gizmos()
@export_range(0,500,0.1,"or_greater","suffix:W") var potencia := 60.0
@export_color_no_alpha var cor := Color.WHITE
## Vazio para todos os fundos. Para uma variante, use o nome da pasta.
@export var variante := ""
