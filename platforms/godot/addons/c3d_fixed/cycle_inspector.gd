@tool
extends EditorInspectorPlugin
## O controle e o relogio pertencem ao Inspetor. Nenhum estado de ensaio e salvo.
const Cycle = preload("cycle.gd")


func _can_handle(object: Object) -> bool:
	return object is Cycle


func _parse_begin(object: Object) -> void:
	var panel := preload("cycle_preview.gd").new()
	panel.name = "C3DCyclePreview"
	panel.cycle = object
	add_custom_control(panel)
