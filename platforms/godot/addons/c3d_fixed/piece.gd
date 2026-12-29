@tool
class_name C3DPeca
extends MeshInstance3D
## Propriedades opcionais da malha para o bake. As medidas sao locais.
@export_range(0,0.5,0.001,"or_greater","suffix:m") var chanfro := 0.0
@export_range(0,0.5,0.001,"or_greater","suffix:m") var espessura := 0.0
## Vazio para todos os fundos. Para uma variante, use o nome da pasta.
@export var variante := ""
