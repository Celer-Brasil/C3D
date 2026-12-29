@tool
extends EditorNode3DGizmoPlugin

const AreaLight = preload("area_light.gd")


func _init() -> void:
	create_material("panel",Color("ffdb7b"),false,true)


func _get_gizmo_name() -> String:
	return "C3D Area"


func _has_gizmo(node: Node3D) -> bool:
	return node is AreaLight


func _redraw(gizmo: EditorNode3DGizmo) -> void:
	gizmo.clear()
	var area := gizmo.get_node_3d() as AreaLight
	var x := Vector3.RIGHT * area.tamanho.x * 0.5
	var y := Vector3.UP * area.tamanho.y * 0.5
	var tip := Vector3.FORWARD * 0.45
	var lines := PackedVector3Array([-x-y,x-y,x-y,x+y,x+y,-x+y,-x+y,-x-y,
		Vector3.ZERO,tip,tip,tip+Vector3(0.08,0,0.1),tip,tip+Vector3(-0.08,0,0.1)])
	gizmo.add_lines(lines,get_material("panel",gizmo))
	gizmo.add_collision_segments(lines)
