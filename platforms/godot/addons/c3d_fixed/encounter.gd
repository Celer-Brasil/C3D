@tool
extends Marker3D
## Raio de percepção do encontro. Zero herda o valor do perfil de combate.
@export_range(0.0,20.0,0.05,"suffix:m") var perception := 0.0:
	set(value):
		perception = value
		refresh()


func refresh() -> void:
	if Engine.is_editor_hint() and is_inside_tree():
		update_configuration_warnings()
		update_gizmos()


func _get_configuration_warnings() -> PackedStringArray:
	if not is_finite(perception) or perception < 0.0 or perception > 20.0:
		return ["Use uma percepção entre 0 e 20 metros."]
	if not basis.is_equal_approx(Basis(Vector3.UP,rotation.y)):
		return ["Use apenas rotação no eixo Y e escala unitária."]
	return []


func c3d_encounter() -> Dictionary:
	return {"radius":perception}
