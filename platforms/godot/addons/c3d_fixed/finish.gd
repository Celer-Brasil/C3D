@tool
class_name C3DAcabamento
extends StandardMaterial3D
## A cor, o metal, a rugosidade e a emissao usam os controles normais do material.
@export_group("Fundo C3D")
@export_enum("liso","gasto","tabua","tijolo","azulejo","molhado","agua") var acabamento := "liso"
@export_range(0.01,100,0.01,"or_greater") var escala := 1.0
## Desativado usa uma sombra derivada da cor principal.
@export var sombra_personalizada := false
@export_color_no_alpha var sombra := Color.BLACK
