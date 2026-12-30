@tool
class_name C3DGrade
extends Control
## Recorta uma area do painel em alvos de toque em ordem de leitura.
## O desenho e o teste de toque usam os mesmos centros e tamanhos inteiros.
signal layout_changed

@export var cells := Vector2i(3,3):
	set(value):
		cells = value
		_changed()
@export_range(0,32,1,"suffix:px") var inset := 2:
	set(value):
		inset = value
		_changed()


func _changed() -> void:
	if is_inside_tree():
		update_configuration_warnings()
		layout_changed.emit()


func _ready() -> void:
	if Engine.is_editor_hint():
		resized.connect(update_configuration_warnings)


func _get_configuration_warnings() -> PackedStringArray:
	return _warnings(get_rect())


func _warnings(rect: Rect2) -> PackedStringArray:
	if cells.x < 1 or cells.y < 1 or cells.x > 64 or cells.y > 64:
		return ["Use entre 1 e 64 linhas e colunas."]
	var step := rect.size / Vector2(cells)
	if step != step.floor() or rect.position != rect.position.floor():
		return ["Use posicao inteira e dimensoes multiplas de %d x %d." % [cells.x,cells.y]]
	if inset < 0 or minf(step.x,step.y) <= 2*inset:
		return ["Reduza a margem interna das celulas."]
	return []


## Fora da arvore use o retangulo calculado por Author.controls com as ancoras.
func areas(rect: Rect2, errors: PackedStringArray) -> Array:
	var warnings := _warnings(rect)
	if warnings:
		errors.append_array(warnings)
		return []
	var step := Vector2i(rect.size) / cells
	var rects := []
	for row in cells.y:
		for col in cells.x:
			var center := Vector2i(rect.position) + Vector2i(col,row)*step + step/2
			rects.append([center.x,center.y,step.x-2*inset,step.y-2*inset])
	return rects
