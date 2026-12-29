@tool
extends Node3D
## A camera atual tem preferencia nas zonas sobrepostas para evitar cortes repetidos.

signal cut(camera: Camera3D)
@export var title: String
@export var dimensions: Vector2
@export var ambient: Color
@export_group("Editor preview")
## Oculta na previa as pecas inteiras acima desta altura. Zero mostra tudo.
@export_range(0,10,0.05,"suffix:m") var hide_above := 2.45:
	set(value):
		hide_above = value
		if Engine.is_editor_hint() and is_inside_tree():
			_update_preview()

## Nome da variante para a previa 3D. Vazio mostra a sala base.
@export var preview_variant := "":
	set(value):
		preview_variant = value
		if Engine.is_editor_hint() and is_inside_tree():
			_update_preview()

var _preview_model: Node3D
var _upper: Array[MeshInstance3D] = []
var view: Camera3D
var variant := ""
var _plate: MeshInstance3D


func _update_preview() -> void:
	if not is_instance_valid(_preview_model):
		return
	for piece in _upper:
		if is_instance_valid(piece):
			piece.show()
	_upper.clear()
	var inverse := global_transform.affine_inverse()
	for piece: MeshInstance3D in _preview_model.find_children("*","MeshInstance3D",true,false):
		if not piece.visible or not piece.mesh:
			continue
		var box: AABB = (inverse * piece.global_transform) * piece.get_aabb()
		var other: bool = "variante" in piece and piece.variante and piece.variante != preview_variant
		if other or (hide_above > 0.0 and box.position.y >= hide_above):
			_upper.append(piece)
			piece.hide()


func _ready() -> void:
	if Engine.is_editor_hint():
		var path := "res://cenarios/%s.tscn" % name
		if ResourceLoader.exists(path):
			_preview_model = (load(path) as PackedScene).instantiate()
			_preview_model.name = "PreviaC3D"
			add_child(_preview_model, false, Node.INTERNAL_MODE_BACK)
			_update_preview()
		return
	_plate = MeshInstance3D.new()
	_plate.name = "Fundo"
	var quad := QuadMesh.new()
	quad.size = Vector2(2, 2)
	_plate.mesh = quad
	_plate.extra_cull_margin = 100.0
	_plate.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var material := ShaderMaterial.new()
	material.shader = preload("plate.gdshader")
	_plate.material_override = material
	add_child(_plate)
	if get_parent() == get_tree().root:
		_preview.call_deferred()


func _preview() -> void:
	var scene: String = ProjectSettings.get_setting("c3d_fixed/preview", "")
	if not scene:
		var camera: Camera3D = $Cameras.get_child(0)
		var point: Vector2 = camera.zone.get_center()
		follow(Vector3(point.x, 0, -point.y))
		return
	var tree := get_tree()
	var preview := (load(scene) as PackedScene).instantiate()
	preview.preview_room(name)
	tree.root.add_child(preview)
	tree.current_scene = preview
	queue_free()


func follow(point: Vector3, background := "") -> Camera3D:
	var next := view
	if not view or not view.accepts(point):
		for camera in $Cameras.get_children():
			if camera.accepts(point):
				next = camera
				break
	if not next:
		next = $Cameras.get_child(0)
	if next != view or variant != background:
		view = next
		variant = background
		view.activate(_plate, variant)
		cut.emit(view)
	return view
