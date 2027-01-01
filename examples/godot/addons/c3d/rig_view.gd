@tool
extends SubViewportContainer
## A private world for each actor. Only cameras rotate, so the transfer
## always sees the original skeleton transform.
signal orbit(delta: Vector2, factor: float)
var viewport := SubViewport.new()
var camera := Camera3D.new()
var overlay := Control.new()
var actor: Node
var rig: Skeleton3D
var focus := Vector3.ZERO
var extent := 1.0
var yaw := 0.58
var pitch := 0.13
var zoom := 1.0
var front_z := false
var highlighted := -1
var skeleton_visible := false
var accent := Color("81e2ce")


func _ready() -> void:
	stretch = true
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	tooltip_text = "Arraste para girar as duas câmeras. Use a roda para aproximar."
	viewport.own_world_3d = true
	viewport.msaa_3d = Viewport.MSAA_4X
	viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	add_child(viewport)
	viewport.add_child(camera)
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.current = true
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("112331")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("d1e6ff")
	env.ambient_light_energy = 0.56
	camera.environment = env
	for side in [1,-1]:
		var light := DirectionalLight3D.new()
		light.rotation_degrees = Vector3(-40,38,0) if side==1 else Vector3(-24,-137,0)
		light.light_color = Color("fff2dd") if side==1 else Color("95e4ff")
		light.light_energy = 1.18
		viewport.add_child(light)
	var lines := ImmediateMesh.new()
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_color = Color("28404d")
	lines.surface_begin(Mesh.PRIMITIVE_LINES,mat)
	for i in range(-12,13):
		for j in [-3,3]:
			lines.surface_add_vertex(Vector3(i*0.25,0,j))
		for j in [-3,3]:
			lines.surface_add_vertex(Vector3(j,0,i*0.25))
	lines.surface_end()
	var plane := MeshInstance3D.new()
	plane.mesh = lines
	viewport.add_child(plane)
	add_child(overlay)
	overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	overlay.draw.connect(_draw_bones)
	resized.connect(frame)
	frame()


func clear() -> void:
	if actor:
		actor.free()
	actor = null
	rig = null
	highlighted = -1
	overlay.queue_redraw()
	viewport.render_target_update_mode = SubViewport.UPDATE_ONCE


func display(node: Node, skeleton: Skeleton3D) -> void:
	clear()
	actor = node
	rig = skeleton
	actor.process_mode = Node.PROCESS_MODE_DISABLED
	for tree in actor.find_children("*","AnimationTree"):
		tree.active = false
	for player in actor.find_children("*","AnimationPlayer"):
		player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
		player.autoplay = ""
	viewport.add_child(actor)
	camera.current = true
	var bounds := AABB(rig.get_bone_global_rest(0).origin,Vector3.ZERO)
	for i in rig.get_bone_count():
		bounds = bounds.expand(rig.get_bone_global_rest(i).origin)
	focus = rig.global_transform*bounds.get_center()
	extent = maxf(0.2,bounds.size.y*0.77)
	frame()


func frame() -> void:
	if not is_node_ready() or not is_inside_tree():
		return
	var heading := yaw - (PI/2 if front_z else 0.0)
	camera.size = extent*2.0*zoom*maxf(1.0,0.69*size.y/maxf(1,size.x))
	camera.position = focus+Vector3(sin(heading),tan(pitch),cos(heading))*extent*5
	camera.look_at(focus)
	refresh()


func refresh() -> void:
	viewport.render_target_update_mode = SubViewport.UPDATE_ONCE
	overlay.queue_redraw()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and event.button_mask & MOUSE_BUTTON_MASK_LEFT:
		orbit.emit(event.relative*0.009,1.0)
	elif event is InputEventMouseButton and event.pressed:
		if event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
			orbit.emit(Vector2.ZERO,0.88 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 1.0/0.88)


func _draw_bones() -> void:
	if not rig or not skeleton_visible:
		return
	var points := PackedVector2Array()
	for b in rig.get_bone_count():
		points.append(camera.unproject_position(rig.global_transform*rig.get_bone_global_pose(b).origin))
	for b in points.size():
		var parent := rig.get_bone_parent(b)
		if parent>=0:
			overlay.draw_line(points[parent],points[b],Color("07131edd"),3,true)
			overlay.draw_line(points[parent],points[b],accent,1.4,true)
		overlay.draw_circle(points[b],2.6,accent)
	if highlighted>=0 and highlighted<points.size():
		overlay.draw_circle(points[highlighted],7,Color("07131e"))
		overlay.draw_circle(points[highlighted],5,Color("ff824d"))
