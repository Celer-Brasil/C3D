@tool
extends EditorNode3DGizmoPlugin

const Target = preload("target.gd")


func _init() -> void:
	create_material("reach",Color("ffbe59"),false,true)
	create_material("free",Color("59e8cf"),false,true)


func _get_gizmo_name() -> String:
	return "C3D Interaction"


func _has_gizmo(node: Node3D) -> bool:
	return node is Target


func ring(center: Vector3, radius: float, inverse: Transform3D) -> PackedVector3Array:
	var points := PackedVector3Array()
	for i in 64:
		for k in [i,i+1]:
			var angle: float = TAU*k/64.0
			points.append(inverse * (center + Vector3(cos(angle),0,sin(angle))*radius))
	return points


func _redraw(gizmo: EditorNode3DGizmo) -> void:
	gizmo.clear()
	if not gizmo.is_selected():
		return
	var target := gizmo.get_node_3d() as Target
	var root := EditorInterface.get_edited_scene_root() as Node3D
	if not root or not target or not target.is_inside_tree() or target._get_configuration_warnings():
		return
	var pose := root.global_transform.affine_inverse() * target.global_transform
	var p := target.center(pose.origin)
	var floor_point := Vector3(p.x,0.03,-p.y)
	var inverse := pose.affine_inverse()
	var outline := ring(floor_point,target.reach,inverse)
	outline.append(Vector3.ZERO)
	outline.append(inverse*floor_point)
	gizmo.add_lines(outline,get_material("reach",gizmo))
	if target.free_radius > 0.0:
		gizmo.add_lines(ring(floor_point,target.free_radius,inverse),get_material("free",gizmo))
