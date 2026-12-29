@tool
extends EditorNode3DGizmoPlugin
## Desenho local no plano X/-Z. A frente do modelo C3D aponta para +X.
const Encounter = preload("encounter.gd")
const HEIGHT := 0.065
var history: EditorUndoRedoManager


func _init() -> void:
	create_material("sense",Color("63f1da"),false,true)
	create_material("start",Color("ffc65b"),false,true)
	create_material("hit",Color("ff7263"),false,true)
	create_handle_material("handle")


func _get_gizmo_name() -> String:
	return "C3D Encounter"


func _has_gizmo(node: Node3D) -> bool:
	return node is Encounter


func arc(radius: float, degrees: float) -> PackedVector3Array:
	var lines := PackedVector3Array()
	var center := Vector3.UP * HEIGHT
	var angle := deg_to_rad(degrees)
	var steps := maxi(12,ceili(degrees/2.5))
	var prev := center + Vector3.RIGHT.rotated(Vector3.UP,-angle)*radius
	if degrees < 180.0:
		lines.append(center)
		lines.append(prev)
	for i in range(1,steps+1):
		var next := center + Vector3.RIGHT.rotated(Vector3.UP,angle*(2.0*i/steps-1.0))*radius
		lines.append(prev)
		lines.append(next)
		prev = next
	if degrees < 180.0:
		lines.append(prev)
		lines.append(center)
	return lines


func _redraw(gizmo: EditorNode3DGizmo) -> void:
	gizmo.clear()
	if not gizmo.is_selected():
		return
	var node := gizmo.get_node_3d() as Encounter
	if not node or node._get_configuration_warnings():
		return
	var data := node.c3d_encounter()
	if data.radius > 0:
		gizmo.add_lines(arc(data.radius,180.0),get_material("sense",gizmo))
		var handles := PackedVector3Array()
		for axis in [Vector3.RIGHT,Vector3.LEFT,Vector3.FORWARD,Vector3.BACK]:
			handles.append(axis*data.radius + Vector3.UP*HEIGHT)
		gizmo.add_handles(handles,get_material("handle",gizmo),PackedInt32Array([0,1,2,3]))
	for key in ["start","hit"]:
		if data.has(key):
			var sector: Vector2 = data[key]
			gizmo.add_lines(arc(sector.x,sector.y),get_material(key,gizmo))


func _get_handle_name(_gizmo: EditorNode3DGizmo, _id: int, _secondary: bool) -> String:
	return "Percepção (m)"


func _get_handle_value(gizmo: EditorNode3DGizmo, _id: int, _secondary: bool) -> Variant:
	return (gizmo.get_node_3d() as Encounter).perception


func _set_handle(gizmo: EditorNode3DGizmo, _id: int, _secondary: bool, camera: Camera3D, screen_pos: Vector2) -> void:
	var node := gizmo.get_node_3d() as Encounter
	var inverse := node.global_transform.affine_inverse()
	var eye := inverse * camera.project_ray_origin(screen_pos)
	var ray := inverse.basis * camera.project_ray_normal(screen_pos)
	var point = Plane(Vector3.UP,HEIGHT).intersects_ray(eye,ray)
	if point != null:
		node.perception = clampf(snappedf(Vector2(point.x,point.z).length(),0.05),0.05,20.0)


func _commit_handle(gizmo: EditorNode3DGizmo, _id: int, _secondary: bool, restore: Variant, cancel: bool) -> void:
	var node := gizmo.get_node_3d() as Encounter
	if cancel:
		node.perception = restore
	elif node.perception != restore:
		history.create_action("Ajustar percepção do encontro",UndoRedo.MERGE_DISABLE,node)
		history.add_do_property(node,"perception",node.perception)
		history.add_undo_property(node,"perception",restore)
		history.commit_action(false)
