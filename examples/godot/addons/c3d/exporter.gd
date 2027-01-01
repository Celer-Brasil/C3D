@tool
extends RefCounted

# O carregador pode devolver PackedScene mesmo com dependencias ausentes.
class ErrorMonitor extends Logger:
	var failed := false

	func _log_error(_function: String, _file: String, _line: int, _code: String, _reason: String,
			_notify: bool, kind: int, _traces: Array[ScriptBacktrace]) -> void:
		if kind != ERROR_TYPE_WARNING:
			failed = true


const Spatial = preload("spatial.gd")
const Limbo := preload("limbo.gd")
const OPTIONS_FILE := "res://c3d.export.json"
const SkinExport = preload("skin.gd")
var skins: Dictionary = {}
var animation := preload("animation.gd").new()
var physics := preload("physics.gd").new()
var textures: Array[String] = []
var texture_ids: Dictionary = {}
var surroundings: Dictionary = {}
var static_triangles := 0
var controllers: Array[Dictionary] = []
var regions: Array[Dictionary] = []
var scenery: Array[Dictionary] = []
var gameplay := preload("gameplay.gd").new()
var bridge := preload("addon_bridge.gd").new()
var procedural: Array[Dictionary] = []
var groups: Array[Dictionary] = []
var meshes: Array[MeshInstance3D] = []
var transforms: Array[Transform3D] = []
var preview_path: String
var report: String
var objects: Array[Dictionary] = []
var timers: Array[Dictionary] = []
var links: Array[Dictionary] = []
var sources: Dictionary = {}
var presentation := preload("presentation.gd").new()
var follow: Dictionary = {}
var lights: Array[Dictionary] = []
var cameras: Array[Dictionary] = []
var ocean := false
var storm := ""
var atmosphere: Dictionary = {}
var errors: PackedStringArray = []
# Perdas aceitaveis na S31: o no existe no PC e some ou muda na placa. Entram
# no relatorio em vez de so passarem pelo Output do editor.
var warnings: PackedStringArray = []
# Teclas, botoes e gamepad do InputMap que o runtime da S31 le pelo barramento Input.
var actions_bus: Dictionary = {}


func _warn(message: String) -> void:
	warnings.append(message)
	push_warning(message)


# Codigos HID do barramento Input do CelerOS para as teclas do _actions().
const BUS_KEYS := {KEY_A: 4, KEY_D: 7, KEY_W: 26, KEY_S: 22, KEY_E: 8, KEY_SPACE: 44, KEY_ENTER: 40,
	KEY_LEFT: 80, KEY_RIGHT: 79, KEY_UP: 82, KEY_DOWN: 81}
const DIRECTIONS := ["left", "right", "up", "down", "accept"]


# Godot olha para -Z, com Y para cima. C3D olha para +X, com Z para cima.
func _xyz(v: Vector3) -> Array:
	return [-v.z, -v.x, v.y]


func _texture(surface: Dictionary, mat: BaseMaterial3D, arrays: Array, path: String) -> void:
	var tex := mat.albedo_texture
	if not tex:
		return
	if mat.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
		surface.alpha = mat.albedo_color.a
		if mat.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
			surface.cutoff = mat.alpha_scissor_threshold
	if arrays[Mesh.ARRAY_TEX_UV] == null or mat.uv1_triplanar:
		errors.append(path + ": forneca UV1 sem projecao triplanar.")
		return
	if not texture_ids.has(tex):
		var image := tex.get_image()
		if (not image or image.is_empty()) and tex is NoiseTexture2D and tex.noise:
			# The scene may be read before the asynchronous texture is ready.
			image = tex.noise.get_image(tex.width, tex.height, tex.invert, tex.in_3d_space, tex.normalize)
			if tex.color_ramp:
				image.convert(Image.FORMAT_RGBA8)
				for y in image.get_height():
					for x in image.get_width():
						image.set_pixel(x,y,tex.color_ramp.sample(image.get_pixel(x,y).r))
		if not image or image.is_empty() or (image.is_compressed() and image.decompress() != OK):
			errors.append(path + ": textura indisponivel. Reimporte como Lossless.")
			return
		var factor := minf(1.0, 128.0 / maxi(image.get_width(), image.get_height()))
		if factor < 1:
			var original := maxi(image.get_width(), image.get_height())
			image.resize(maxi(1, roundi(image.get_width() * factor)), maxi(1, roundi(image.get_height() * factor)), Image.INTERPOLATE_LANCZOS)
			_warn(path + ": textura de %d px reduzida para %d px na S31." % [original, maxi(image.get_width(), image.get_height())])
		texture_ids[tex] = textures.size()
		textures.append(Marshalls.raw_to_base64(image.save_png_to_buffer()))
	var uv: Array[Array] = []
	for coord: Vector2 in arrays[Mesh.ARRAY_TEX_UV]:
		uv.append([coord.x * mat.uv1_scale.x + mat.uv1_offset.x, coord.y * mat.uv1_scale.y + mat.uv1_offset.y])
	surface.merge({"uv": uv, "texture": texture_ids[tex], "repeat": mat.texture_repeat})


func _mesh(node: MeshInstance3D, world: Transform3D, path: String, tint := Color.WHITE, instanced := false) -> void:
	var mesh := node.mesh
	if not mesh:
		if node.get_script():
			errors.append(path + ": controlador sem malha.")
		return
	var det := world.basis.determinant()
	if is_zero_approx(det) or node.get_blend_shape_count() or not (mesh is ArrayMesh or mesh is PrimitiveMesh):
		errors.append(path + ": use uma malha sem blend shapes e com escala nao nula.")
		return
	var skin: SkinExport
	var puppet := bridge.PuppetExport.sibling(node)
	if puppet:
		bridge.rig_meshes[path] = {"puppet":puppet.get_instance_id(),"mesh":node,"world":world}
	var deferred_skin: bool = node.get_meta("c3d_rest_pose",false) or puppet!=null
	var surfaces: Array[Dictionary] = []
	for i in mesh.get_surface_count():
		if mesh is ArrayMesh and mesh.surface_get_primitive_type(i) != Mesh.PRIMITIVE_TRIANGLES:
			errors.append(path + ": use triangulos.")
			return
		var material := node.get_active_material(i)
		if material is ShaderMaterial:
			material = Spatial.convert(material)
			if not material:
				errors.append(path + ": ShaderMaterial fora do subconjunto spatial unshaded de ALBEDO.")
				return
		var color := Color.WHITE
		var double_sided := false
		var unshaded := false
		var emission := Color(0, 0, 0, 0)
		if material:
			var mat := material as BaseMaterial3D
			var cutout := mat != null and OS.get_cmdline_user_args().has("--native-app") \
					and mat.albedo_texture != null and not mat.vertex_color_use_as_albedo \
					and mat.blend_mode == BaseMaterial3D.BLEND_MODE_MIX \
					and mat.transparency in [BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR, BaseMaterial3D.TRANSPARENCY_ALPHA_DEPTH_PRE_PASS]
			if not mat or (mat.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED and not cutout) \
					or mat.cull_mode == BaseMaterial3D.CULL_FRONT or mat.emission_texture:
				errors.append(path + ": use cor de albedo opaca e descarte traseiro ou desativado.")
				return
			color = mat.albedo_color
			if mat.emission_enabled:
				emission = mat.emission * mat.emission_energy_multiplier
				emission.a = 0.0
			double_sided = mat.cull_mode == BaseMaterial3D.CULL_DISABLED
			unshaded = mat.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED
		var arrays := mesh.surface_get_arrays(i)
		if arrays.is_empty() or arrays[Mesh.ARRAY_VERTEX] == null:
			errors.append(path + ": faltam vertices.")
			return
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var points: Array[Array] = []
		var surface := {"points": points, "double": double_sided}
		if arrays[Mesh.ARRAY_BONES] != null and not deferred_skin:
			if instanced or arrays[Mesh.ARRAY_WEIGHTS] == null:
				errors.append(path + ": use uma malha individual com pesos.")
				return
			if not skin:
				skin = SkinExport.new()
				var issue := skin.prepare(node, world)
				if not issue.is_empty():
					errors.append(path + ": " + issue)
					return
			var issue := skin.bind_vertices(surface, arrays)
			if not issue.is_empty():
				errors.append(path + ": " + issue)
				return
		else:
			for v in verts:
				points.append(_xyz(world.basis * v))
		if material and material.vertex_color_use_as_albedo:
			color *= tint
			if arrays[Mesh.ARRAY_COLOR] != null:
				var colors := PackedInt32Array()
				for c: Color in arrays[Mesh.ARRAY_COLOR]:
					if not material.vertex_color_is_srgb:
						c = c.linear_to_srgb()
					colors.append((color * c + emission).clamp().to_rgba32() >> 8)
				surface.colors = colors
		surface.color = (color + emission).clamp().to_rgba32() >> 8
		surface.glow = unshaded or emission.v > 0.0
		var indices := PackedInt32Array()
		if arrays[Mesh.ARRAY_INDEX] != null:
			indices = arrays[Mesh.ARRAY_INDEX]
		else:
			indices = PackedInt32Array(range(verts.size()))
		# Godot usa ordem horaria. Uma reflexao ja inverteu a face.
		if det > 0:
			for j in range(2, indices.size(), 3):
				var tmp := indices[j]
				indices[j] = indices[j - 1]
				indices[j - 1] = tmp
		surface.indices = indices
		surfaces.append(surface)
		if material:
			_texture(surface, material, arrays, path)
	if skin:
		for surface in surfaces:
			if not surface.has("joints"):
				errors.append(path + ": use pesos em todas as superficies.")
				return
		if skin.mixed:
			_warn("%s: %d vertices com varios pesos. Usando o osso dominante." % [path, skin.mixed])
		skins[node] = skin
	elif node.skin and not deferred_skin:
		errors.append(path + ": Skin sem pesos.")
		return
	var item := {"path": path, "at": _xyz(world.origin), "surfaces": surfaces}
	if node.has_meta("c3d_faces"):
		if skin:
			errors.append(path + ": c3d_faces requer malha rígida ou c3d_rest_pose")
			return
		item.face_target = clampi(int(node.get_meta("c3d_faces")),12,2048)
		if node.has_meta("c3d_detail"):
			var detail: Vector3 = node.get_meta("c3d_detail")
			item.detail = _xyz(world.basis * detail)
	if node.get_meta("c3d_sway", false):
		if not node.get_script() or not node.visible:
			errors.append(path + ": c3d_sway exige uma malha visivel com script.")
			return
		item.sway = true
	if node.visibility_range_begin > 0 or node.visibility_range_end > 0:
		if skin or node.get_script() or node.visibility_range_begin > 0 or node.visibility_range_end_margin > 0 \
				or node.visibility_range_fade_mode != GeometryInstance3D.VISIBILITY_RANGE_FADE_DISABLED:
			errors.append(path + ": use Visibility Range End em malha fixa sem margem ou fade.")
			return
		var box := node.custom_aabb if node.custom_aabb != AABB() else mesh.get_aabb()
		item.center = _xyz(world * box.get_center())
		item.end = node.visibility_range_end
	meshes.append(node)
	transforms.append(world)
	objects.append(item)


# A malha temporaria usa o mesmo caminho de material, UV e orientacao de um GLB.
func _piece(proxy: MeshInstance3D, world: Transform3D, path: String, tint := Color.WHITE) -> void:
	var before := objects.size()
	_mesh(proxy, world, path, tint, true)
	if objects.size() > before:
		var piece: Dictionary = objects.pop_back()
		for surface in piece.surfaces:
			static_triangles += int(surface.indices.size() / 3.0)
		if static_triangles > 5000:
			errors.append(path + ": limite de 5000 triangulos por cena.")
		scenery.append(piece)
		meshes.pop_back()
		transforms.pop_back()


func _instances(node: MultiMeshInstance3D, world: Transform3D, path: String) -> void:
	var data := node.multimesh
	if not data or not data.mesh or data.transform_format != MultiMesh.TRANSFORM_3D or data.use_custom_data:
		errors.append(path + ": use MultiMesh 3D com malha e sem dados de shader personalizados.")
		return
	var count := data.visible_instance_count if data.visible_instance_count >= 0 else data.instance_count
	if count == 0:
		return
	# O servidor headless devolve identidade em get_instance_transform().
	# O buffer salvo contem tres linhas de quatro floats e a cor opcional.
	var values := data.buffer
	var stride := 16 if data.use_colors else 12
	if values.size() != stride * data.instance_count or count > 5000:
		errors.append(path + ": confira o buffer salvo e o limite de 5000 triangulos.")
		return
	var proxy := MeshInstance3D.new()
	proxy.mesh = data.mesh
	proxy.material_override = node.material_override
	for i in count:
		var k := i * stride
		var local := Transform3D(Vector3(values[k], values[k+4], values[k+8]),
			Vector3(values[k+1], values[k+5], values[k+9]), Vector3(values[k+2], values[k+6], values[k+10]),
			Vector3(values[k+3], values[k+7], values[k+11]))
		var tint := Color.WHITE
		if data.use_colors:
			tint = Color(values[k+12], values[k+13], values[k+14], values[k+15])
		_piece(proxy, world * local, "%s[%d]" % [path,i], tint)
		if not errors.is_empty():
			break
	proxy.free()


func _grid(grid: GridMap, world: Transform3D, path: String) -> void:
	var lib := grid.mesh_library
	if not lib:
		errors.append(path + ": selecione uma MeshLibrary.")
		return
	var proxy := MeshInstance3D.new()
	var cells := grid.get_used_cells()
	cells.sort()
	for cell in cells:
		var id := grid.get_cell_item(cell)
		var label := path + " " + str(cell)
		if not lib.get_item_list().has(id):
			errors.append(label + ": item ausente da MeshLibrary.")
			break
		var basis := grid.get_basis_with_orthogonal_index(grid.get_cell_item_orientation(cell))
		var local := Transform3D(basis * grid.cell_scale, grid.map_to_local(cell))
		var at := world * local
		proxy.mesh = lib.get_item_mesh(id)
		if proxy.mesh:
			_piece(proxy, at * lib.get_item_mesh_transform(id), label)
		var shapes := lib.get_item_shapes(id)
		for i in range(0, shapes.size(), 2):
			physics.wall(shapes[i], at * shapes[i+1], grid.collision_layer, label)
		if not errors.is_empty():
			break
	proxy.free()


func _environment(env: Environment, path: String) -> void:
	if not env:
		return
	if not surroundings.is_empty():
		errors.append(path + ": use apenas um WorldEnvironment.")
		return
	surroundings.path = path
	if env.background_mode == Environment.BG_COLOR:
		var background := env.background_color * env.background_energy_multiplier
		surroundings.background = background.clamp().to_rgba32() >> 8
	elif env.background_mode == Environment.BG_CLEAR_COLOR:
		# Como no Godot: a clear color do projeto pinta o fundo.
		surroundings.background = _clear_color()
	elif env.background_mode == Environment.BG_SKY and env.sky and env.sky.sky_material is ProceduralSkyMaterial and OS.get_cmdline_user_args().has("--native-app"):
		pass # The native scene compiler exports the sky and its material bindings.
	elif env.background_mode == Environment.BG_SKY and env.sky and env.sky.sky_material is ShaderMaterial and OS.get_cmdline_user_args().has("--native-app"):
		var cube := Spatial.cube_sky(env.sky.sky_material)
		if cube.is_empty():
			_warn(path + ": shader de céu sem suporte, esperado samplerCube com EYEDIR. A S31 usa a clear color.")
		else:
			cube.gain *= env.background_energy_multiplier
			var basis := Basis.from_euler(env.sky_rotation).inverse()
			cube.rotation = []
			for v: Vector3 in [basis.x,basis.y,basis.z]:
				cube.rotation.append([v.x,v.y,v.z])
			surroundings.cubemap = cube
	elif env.background_mode != Environment.BG_CLEAR_COLOR:
		_warn(path + ": a S31 não exporta céu, panorama nem pós-processo. Use fundo Color para pintar a mesma cor do PC.")
	match env.ambient_light_source:
		Environment.AMBIENT_SOURCE_COLOR:
			var ambient := env.ambient_light_color * env.ambient_light_energy
			surroundings.ambient = ambient.clamp().to_rgba32() >> 8
		Environment.AMBIENT_SOURCE_DISABLED:
			surroundings.ambient = 0
		_:
			_warn(path + ": para controlar a luz ambiente use Color ou Disabled.")


# Adaptador opcional para a camada de clima antes do HUD. A tela tem
# 1024 x 600 e o emissor linear atravessa a altura em uma vida.
func _atmosphere(layer: CanvasLayer, path: String) -> void:
	var fields: Variant = layer.get_meta("c3d_atmosphere")
	var target: Variant = layer.get_meta("c3d_lamp", null) if layer.has_meta("c3d_lamp") else null
	if not atmosphere.is_empty() or not fields is Dictionary or not target is NodePath:
		errors.append(path + ": use uma camada c3d_atmosphere com c3d_lamp do tipo NodePath.")
		return
	var actor := layer.get_node_or_null(target)
	if not actor is CharacterBody3D:
		errors.append(path + ": c3d_lamp exige CharacterBody3D.")
		return
	var rain: CPUParticles2D
	for child in layer.get_children():
		if child is CPUParticles2D and not rain:
			rain = child
		elif not (child is ColorRect or child.get_class() == "Node2D"):
			errors.append(path + ": camada de clima exige ColorRect, um CPUParticles2D e Node2D opcional.")
			return
	if not rain or rain.amount > 150 or rain.one_shot or rain.gravity != Vector2.ZERO \
			or rain.emission_shape != CPUParticles2D.EMISSION_SHAPE_RECTANGLE or rain.emission_rect_extents.x < 512 \
			or rain.direction.y <= 0 or absf(rain.direction.x) > rain.direction.y or not is_zero_approx(rain.spread) \
			or not is_equal_approx(rain.initial_velocity_min, rain.initial_velocity_max) \
			or rain.lifetime < 0.25 or rain.lifetime > 4.0 or rain.color.a != 1.0:
		errors.append(path + ": use chuva CPUParticles2D linear, retangular, opaca, de 1 a 150 gotas.")
		return
	var speed := rain.direction.normalized() * rain.initial_velocity_min
	if absf(speed.y * rain.lifetime - 600.0) > 60.0:
		errors.append(path + ": as gotas devem cruzar 600 px em uma vida.")
		return
	var base := path.get_slice("/", 0)
	var base_node: Node = layer
	for i in path.count("/"):
		base_node = base_node.get_parent()
	atmosphere = {"lamp": base + "/" + str(base_node.get_path_to(actor)), "amount": rain.amount,
		"speed": speed.y, "slope": speed.x / speed.y, "color": rain.color.to_rgba32()}
	var casters: Array[String] = []
	for item in layer.get_meta("c3d_casters", []):
		var mesh := layer.get_node_or_null(NodePath(item)) as MeshInstance3D
		if not mesh or casters.size() >= 6:
			errors.append(path + ": c3d_casters exige ate seis caminhos de MeshInstance3D.")
			return
		casters.append(base + "/" + str(base_node.get_path_to(mesh)))
	atmosphere.casters = casters
	atmosphere.ground = float(layer.get_meta("c3d_ground", 0.0))
	for key in ["clock", "rain", "strike", "warning", "target"]:
		atmosphere[key] = str(fields.get(key, ""))


# Opt-in dos addons @tool. Consumir só o script deste nó, mantendo os filhos autorados.
func addon_object(node: Node3D, world: Transform3D, path: String) -> Dictionary:
	return tree_object(node.call("_c3d_export"), world, path)


func tree_object(data: Variant, world: Transform3D, path: String) -> Dictionary:
	if not data is Dictionary or data.get("kind") != "flora.v1":
		var reason: String = str(data.get("error", "receita desconhecida")) if data is Dictionary else "esperado Dictionary"
		errors.append(path + ": _c3d_export: " + reason)
		return {}
	if not world.is_finite() or world.basis.determinant() <= 0.000001:
		errors.append(path + ": use uma transformação finita sem espelhamento.")
		return {}
	if data.get("rate", 0) != 0:
		_warn(path + ": crescimento contínuo indisponível na S31. Usando a idade inicial.")
	data.axes = [_xyz(world.basis.x), _xyz(world.basis.y), _xyz(world.basis.z)]
	return {"path": path, "at": _xyz(world.origin), "surfaces": [], "procedure": data}


func _visit(node: Node, parent: Transform3D, path: String) -> void:
	if node is CanvasLayer and node.has_meta("c3d_atmosphere"):
		if node.visible:
			_atmosphere(node, path)
		return
	var world := Transform3D.IDENTITY
	if node is Node3D:
		if not node.visible:
			return
		world = node.transform if node.top_level else parent * node.transform
	if node is Node3D and gameplay.script_path(node) == Limbo.CREATURE:
		Limbo.collect(self,node,world,path)
		return
	if gameplay.collect(self, node, world, path):
		for child in node.get_children():
			_visit(child, world, path + "/" + str(child.name))
		return
	if node is Node3D and bridge.accepts(node):
		procedural.append_array(bridge.collect(self, node, world, path))
		for child in node.get_children():
			_visit(child, world, path + "/" + str(child.name))
		return
	elif node.get_script():
		if not node.get_script() is GDScript:
			errors.append(path + ": use GDScript.")
		elif node.get_class() in ["Node", "Node3D", "Area3D"]:
			var item := {"path": path, "controller": node.get_class()}
			_script(node, item, world)
			controllers.append(item)
		elif not (node is MeshInstance3D or node is CharacterBody3D):
			errors.append(path + ": controlador nao suportado em " + node.get_class())
	if node is CollisionObject3D or node is Camera3D or node is Light3D or node is MultiMeshInstance3D or node is GridMap or node is GPUParticles3D or node is CPUParticles3D:
		var parent_3d: Node3D = node.get_parent_node_3d()
		while parent_3d:
			if parent_3d is PathFollow3D:
				errors.append(path + ": PathFollow3D move apenas grupos de malhas rigidas.")
				break
			parent_3d = parent_3d.get_parent_node_3d()
	if node is Timer:
		if node.paused or node.ignore_time_scale or node.wait_time < 0.001:
			errors.append(path + ": use Timer ativo com intervalo de pelo menos 1 ms.")
		timers.append({"path": path, "wait": node.wait_time, "once": node.one_shot, "auto": node.autostart})
		sources[node] = path
	elif node is Area3D:
		var shapes := node.get_children().filter(func(c: Node) -> bool:
			return c is CollisionShape3D and c.visible and not c.disabled and c.shape != null)
		if not node.monitoring or shapes.size() != 1 or node.get_parent() is CharacterBody3D:
			errors.append(path + ": use Area3D fixa com monitoring e uma forma ativa.")
		sources[node] = path
	if node is AnimationPlayer:
		animation.collect(node)
		return
	if node is CollisionShape3D:
		physics.shape(node, world, path)
	if node is RigidBody3D or node is AnimatableBody3D:
		errors.append(path + ": use StaticBody3D ou CharacterBody3D.")
	if node is CharacterBody3D:
		if not node.get_script() or not node.get_children().any(func(c: Node) -> bool:
			return c is CollisionShape3D and c.visible and not c.disabled and c.shape != null):
			errors.append(path + ": adicione controlador e CollisionShape3D ativo.")
	if node is Area3D or node is Timer or node is CanvasLayer or node is Skeleton3D:
		pass
	elif node is Control or node is AudioStreamPlayer:
		presentation.collect(node, path)
	elif node is WorldEnvironment:
		_environment(node.environment, path)
	elif node is GridMap or node is MultiMeshInstance3D or node is CPUParticles3D or node is GPUParticles3D:
		groups.append({"node": node, "world": world, "path": path})
	elif node is MeshInstance3D:
		if node.get_meta("c3d_ocean", false):
			if ocean or not node.mesh is PlaneMesh or node.get_script() or not is_zero_approx(world.origin.y) or not world.basis.is_equal_approx(Basis.IDENTITY):
				errors.append(path + ": c3d_ocean exige um unico PlaneMesh horizontal em Y=0, sem script.")
			ocean = true
			storm = str(node.get_meta("c3d_storm", ""))
		else:
			_mesh(node, world, path)
	elif node is Camera3D:
		if node.get_parent() is CharacterBody3D and not node.top_level:
			follow[path] = node.get_parent()
		var basis := world.basis.orthonormalized()
		var margem: Variant = node.get_meta("c3d_deadzone", 0.0)
		if typeof(margem) not in [TYPE_FLOAT, TYPE_INT] or not is_finite(margem) or margem < 0 or (margem > 0 and not follow.has(path)):
			errors.append(path + ": c3d_deadzone exige margem positiva em metros e Camera3D de seguimento.")
			margem = 0.0
		cameras.append({"path": path, "deadzone": margem, "current": node.current, "eye": _xyz(world.origin),
			"forward": _xyz(-basis.z), "fov": node.fov, "vertical": node.keep_aspect == Camera3D.KEEP_HEIGHT,
			"viewport": _viewport(),
			"valid": node.projection == Camera3D.PROJECTION_PERSPECTIVE and is_zero_approx(basis.x.y)
				and basis.y.y > 0 and is_zero_approx(node.h_offset) and is_zero_approx(node.v_offset)})
	elif node is DirectionalLight3D or node is OmniLight3D or node is SpotLight3D:
		if node.light_negative:
			errors.append(path + ": luz negativa nao suportada.")
		var light := {"type": "directional" if node is DirectionalLight3D else "point",
			"direction": _xyz(-world.basis.z.normalized()), "at": _xyz(world.origin),
			"color": node.light_color.to_rgba32() >> 8, "power": node.light_energy}
		if node is SpotLight3D:
			if node.spot_angle < 1.0 or node.spot_angle > 90.0:
				errors.append(path + ": use Spot Angle de 1 a 90 graus.")
			light.type = "spot"
			light.outer = node.spot_angle
			light.inner = node.spot_angle / (1.0 + 0.5 * node.spot_angle_attenuation)
		lights.append(light)
	elif node.get_class() not in ["Node3D", "Node", "Marker3D", "Path3D", "PathFollow3D", "StaticBody3D", "CollisionShape3D", "CharacterBody3D"]:
		_warn(path + ": ignorando " + node.get_class() + " na S31. O no continua no PC e no Android.")
	for child in node.get_children():
		_visit(child, world, path + "/" + str(child.name))


static func _clear_color() -> int:
	var color: Color = ProjectSettings.get_setting("rendering/environment/defaults/default_clear_color", Color(0.3, 0.3, 0.3))
	return color.clamp().to_rgba32() >> 8


# A proporcao da viewport do projeto. Godot abre o campo vertical da Camera3D e
# mostra na horizontal o que cabe nela; a S31 usa a mesma referencia em vez do
# formato 1024:600 do painel.
static func _viewport() -> Array:
	return [ProjectSettings.get_setting("display/window/size/viewport_width", 1152),
		ProjectSettings.get_setting("display/window/size/viewport_height", 648)]


# Extrair o modelo sem inserir a instancia na arvore ou executar _ready.
func _template(scene: PackedScene, path: String) -> Dictionary:
	if not scene:
		errors.append(path + ": escolha uma PackedScene no Inspector.")
		return {}
	var node := scene.instantiate()
	var result := {}
	if node is MeshInstance3D and node.mesh and node.visible and not node.top_level \
			and not node.get_script() and not node.get_child_count():
		var count := objects.size()
		_mesh(node, node.transform, path)
		if objects.size() > count:
			result = objects.pop_back()
			meshes.pop_back()
			transforms.pop_back()
	else:
		errors.append(path + ": use PackedScene com uma MeshInstance3D visivel sem filhos ou script.")
	if node:
		node.free()
	return result


func _connections(root: Node) -> void:
	for node: Node in sources:
		for info in node.get_signal_list():
			for link in node.get_signal_connection_list(info.name):
				if not (link.flags & CONNECT_PERSIST):
					continue
				var callback: Callable = link.callable
				var target := callback.get_object() as Node
				if link.flags & (CONNECT_DEFERRED | CONNECT_ONE_SHOT | CONNECT_REFERENCE_COUNTED) \
					or callback.is_custom() or not target or (not root.is_ancestor_of(target) and target != root):
					errors.append(str(sources[node]) + ": use conexao direta e persistente, sem bind.")
					continue
				var path := str(root.name)
				if target != root:
					path += "/" + str(root.get_path_to(target))
				links.append({"source": sources[node], "signal": str(info.name),
					"target": path, "method": str(callback.get_method())})


func _script(owner_node: Node, item: Dictionary, world: Transform3D, root: Node = null) -> void:
	var script := owner_node.get_script() as GDScript
	var parent: Node3D = owner_node.get_parent_node_3d() if owner_node is Node3D else null
	var parent_basis: Basis = Basis.IDENTITY
	while parent and not owner_node.top_level and not item.has("controller"):
		parent_basis = parent.basis * parent_basis
		if parent.top_level:
			break
		parent = parent.get_parent_node_3d()
	# O editor usa placeholders para scripts comuns (sem @tool).
	if not parent_basis.is_equal_approx(Basis.IDENTITY) \
			or (not Engine.is_editor_hint() and not script.can_instantiate()):
		errors.append(item.path + ": confira o script, use pai sem rotacao/escala e separe a animacao.")
		return
	var params := {}
	var templates := {}
	for prop in script.get_script_property_list():
		if prop.usage & PROPERTY_USAGE_EDITOR and prop.type in [TYPE_FLOAT, TYPE_INT, TYPE_BOOL]:
			params[prop.name] = owner_node.get(prop.name)
		elif prop.usage & PROPERTY_USAGE_EDITOR and prop.type == TYPE_VECTOR3:
			var v: Vector3 = owner_node.get(prop.name)
			params[prop.name] = [v.x, v.y, v.z]
		elif prop.usage & PROPERTY_USAGE_EDITOR and prop.type == TYPE_VECTOR2:
			var v: Vector2 = owner_node.get(prop.name)
			params[prop.name] = [v.x, v.y]
		elif prop.usage & PROPERTY_USAGE_EDITOR and prop.class_name == &"PackedScene":
			if not world.basis.is_equal_approx(Basis.IDENTITY):
				errors.append(item.path + ": pai de instancia requer base sem escala ou rotacao.")
			templates[prop.name] = _template(owner_node.get(prop.name), item.path + "/" + str(prop.name))
	var offset: Vector3 = owner_node.position - world.origin if owner_node is Node3D else Vector3.ZERO
	var path := str(item.path)
	if root:
		path = str(root.name)
		if root != owner_node:
			path += "/" + str(root.get_path_to(owner_node))
	sources[owner_node] = path
	item.script = {"templates": templates, "file": script.resource_path, "source": script.source_code,
		"params": params, "path": path, "offset": [offset.x, offset.y, offset.z]}


func _behaviors(root: Node) -> void:
	for i in meshes.size():
		var mesh := meshes[i]
		var clip := animation.bake(mesh, transforms[i])
		if skins.has(mesh):
			var skin: SkinExport = skins[mesh]
			if not clip.is_empty():
				errors.append(objects[i].path + ": anime apenas os ossos ou o controlador do personagem.")
			objects[i].bones = skin.bones
			clip = skin.bake(animation.skeletons.get(skin.rig, {}), errors, objects[i].path)
		if not clip.is_empty():
			objects[i].clip = clip
		var owner_node: Node3D = mesh
		for actor in physics.actors:
			if not actor.is_ancestor_of(mesh):
				continue
			var info: Dictionary = physics.actors[actor]
			owner_node = actor
			if mesh.has_meta("c3d_buoyancy"):
				var supports: Variant = mesh.get_meta("c3d_buoyancy")
				if not ocean or not supports is Vector2 or not supports.is_finite() or minf(supports.x, supports.y) < 0.1 \
						or mesh.get_parent() != actor or not transforms[i].basis.is_equal_approx(Basis.IDENTITY) or skins.has(mesh):
					errors.append(objects[i].path + ": c3d_buoyancy exige oceano, malha direta do corpo e dois bracos positivos em metros.")
				else:
					objects[i].buoyancy = [supports.x, supports.y]
			if (mesh.get_script() and not objects[i].has("buoyancy")) or info.slot >= 0 or not transforms[i].origin.is_equal_approx(info.center):
				errors.append(objects[i].path + ": centralize uma unica malha e coloque o script no personagem.")
			info.slot = i
			if mesh.get_parent() == actor and transforms[i].basis.is_equal_approx(Basis.IDENTITY):
				objects[i].visual = str(mesh.name)
			objects[i].merge({"radius": info.radius, "height": info.height,
				"layer": actor.collision_layer, "mask": actor.collision_mask})
		if owner_node.is_in_group(&"grass_tramplers"):
			objects[i].trample = {
				"radius":owner_node.get_meta("grass_radius",objects[i].get("radius",.45)),
				"strength":owner_node.get_meta("grass_strength",.9),
				"height":owner_node.get_meta("grass_max_height",1.)
			}
		if owner_node.is_in_group(&"villagers"):
			objects[i].villager = true
		if mesh.has_meta("c3d_buoyancy") and owner_node == mesh:
			errors.append(objects[i].path + ": c3d_buoyancy exige CharacterBody3D.")
		var script := owner_node.get_script() as GDScript
		if not script:
			continue
		if not clip.is_empty() and not skins.has(mesh):
			errors.append(objects[i].path + ": separe o script da animacao.")
		_script(owner_node, objects[i], transforms[i], root)
	var emitters: Array[Dictionary] = []
	# So mover objetos estaticos. O indice definitivo alimenta sensores e cameras.
	for group in groups:
		if not errors.is_empty():
			break
		var ancestor: Node3D = group.node
		while ancestor:
			if ancestor is CharacterBody3D or (ancestor is MeshInstance3D and ancestor.get_script()) or animation.tracks.has(ancestor):
				errors.append(group.path + ": coloque a grade, conjunto ou emissor sob um pai fixo.")
				break
			ancestor = null if ancestor.top_level else ancestor.get_parent_node_3d()
		if ancestor:
			continue
		if group.node is GridMap:
			_grid(group.node, group.world, group.path)
		elif group.node is MultiMeshInstance3D:
			_instances(group.node, group.world, group.path)
		else:
			var data := preload("particles.gd").extract(group.node, group.world, group.path, errors)
			if data.is_empty():
				continue
			var proxy := MeshInstance3D.new()
			proxy.mesh = data.mesh
			proxy.material_override = group.node.material_override
			var before := objects.size()
			_mesh(proxy, group.world, group.path, data.tint, true)
			if objects.size() > before:
				var emitter: Dictionary = objects.pop_back()
				meshes.pop_back()
				transforms.pop_back()
				emitter.particles = data.particles
				emitters.append(emitter)
			proxy.free()
	if not scenery.is_empty() or objects.size() > 20 or objects.any(func(o): return o.has("end")):
		var active: Array[Dictionary] = []
		for i in objects.size():
			var obj := objects[i]
			if obj.has("end"):
				if obj.has("clip") or obj.has("radius"):
					errors.append(obj.path + ": Visibility Range requer malha fixa.")
				regions.append(obj)
			elif obj.has("gameplay") or obj.has("face_target") or obj.has("motion") or obj.has("script") or obj.has("clip") or obj.has("radius"):
				for actor in physics.actors:
					if physics.actors[actor].slot == i:
						physics.actors[actor].slot = active.size()
				active.append(obj)
			else:
				scenery.append(obj)
		objects = active
	objects.append_array(emitters)
	objects.append_array(procedural)
	for camera in cameras:
		if follow.has(camera.path):
			var actor = follow[camera.path]
			if physics.actors.has(actor):
				camera.follow = physics.actors[actor].slot
	physics.finish(gameplay.data.get("hero",{}))
	errors.append_array(physics.errors)
	errors.append_array(presentation.errors)
	errors.append_array(animation.errors)


# Preservar os nomes do Input Map. O arraste representa WASD ou setas. Teclado,
# gamepad e mouse do projeto viram tambem o barramento Input da S31 (bus): o
# runtime 3D le os mesmos codigos HID e o estado do gamepad a cada quadro.
func _actions() -> Dictionary:
	var result := {}
	var bus := {"left": [], "right": [], "up": [], "down": [], "accept": [], "pad": false}
	var keys := {KEY_A: "left", KEY_D: "right", KEY_W: "up", KEY_S: "down",
		KEY_E: "accept", KEY_SPACE: "accept", KEY_ENTER: "accept",
		KEY_LEFT: "left", KEY_RIGHT: "right", KEY_UP: "up", KEY_DOWN: "down"}
	for prop in ProjectSettings.get_property_list():
		var key := str(prop.name)
		if not key.begins_with("input/"):
			continue
		var action := key.trim_prefix("input/")
		for event in ProjectSettings.get_setting(key).get("events", []):
			var direction := ""
			if event is InputEventKey:
				var code: int = event.physical_keycode if event.physical_keycode else event.keycode
				direction = keys.get(code, "")
				if direction and BUS_KEYS.has(code) and BUS_KEYS[code] not in bus[direction]:
					bus[direction].append(BUS_KEYS[code])
			elif event is InputEventJoypadButton:
				# A e o clique esquerdo agem; o direcional e o analógico movem.
				var dpad := {JOY_BUTTON_DPAD_UP: "up", JOY_BUTTON_DPAD_DOWN: "down",
					JOY_BUTTON_DPAD_LEFT: "left", JOY_BUTTON_DPAD_RIGHT: "right"}
				direction = "accept" if event.button_index in [JOY_BUTTON_A, JOY_BUTTON_X] else dpad.get(event.button_index, "")
				bus.pad = true
			elif event is InputEventJoypadMotion:
				bus.pad = true
			elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
				direction = "accept"
			if direction:
				result[action] = direction
				break
	if not result.is_empty():
		actions_bus = bus
	return result


func _autoloads(root: Node) -> Array[Dictionary]:
	var omit = root.get_meta("c3d_exclude_autoloads", [])
	if not (omit is Array or omit is PackedStringArray):
		errors.append("c3d_exclude_autoloads requer uma lista de nomes")
		return []
	var list: Array[Dictionary] = []
	for prop in ProjectSettings.get_property_list():
		var key := str(prop.name)
		if not key.begins_with("autoload/"):
			continue
		if key.trim_prefix("autoload/") in omit:
			_warn(key + ": excluído pelo perfil da cena")
			continue
		var path := str(ProjectSettings.get_setting(key))
		if path.begins_with("*uid://"):
			path = "*" + ResourceUID.get_id_path(ResourceUID.text_to_id(path.substr(1)))
		if not path.begins_with("*res://") or not path.ends_with(".gd"):
			errors.append(key + ": use um singleton GDScript derivado de Node.")
			continue
		path = path.substr(1)
		if gameplay.AUTO.get(key.trim_prefix("autoload/")) == path:
			continue # Lowered on authored components, no singleton VM on the board.
		var script := load(path) as GDScript
		if not script or not script.has_source_code() or (not Engine.is_editor_hint() and not script.can_instantiate()):
			errors.append(key + ": script indisponivel.")
			continue
		list.append({"name": key.trim_prefix("autoload/"), "file": path,
			"source": script.source_code})
	return list


func extract(root: Node) -> Dictionary:
	bridge.prepare(self, root)
	_visit(root, Transform3D.IDENTITY, str(root.name))
	bridge.finish(self)
	gameplay.finish(self)
	_behaviors(root)
	_connections(root)
	# Sem WorldEnvironment, o Godot pinta a clear color do projeto.
	if surroundings.is_empty():
		surroundings = {"background": _clear_color()}
	return {"name": str(root.name), "file": root.scene_file_path, "objects": objects, "scenery": scenery,
		"controllers": controllers, "ocean": ocean, "regions": regions, "actions": _actions(), "bus": actions_bus,
		"gameplay": gameplay.data, "events": {"atmosphere": atmosphere, "storm": storm, "autoloads": _autoloads(root), "timers": timers, "areas": physics.areas, "links": links,
			"hud": presentation.hud, "audio": presentation.audio},
		"environment": surroundings, "lights": lights, "cameras": cameras, "textures": textures, "solids": physics.solids}


# Apenas destinos literais. Cada arquivo entra uma vez, inclusive em ciclos.
func _levels(root: Node) -> Array[Dictionary]:
	var levels: Array[Dictionary] = [extract(root)]
	var paths := [root.scene_file_path]
	var pattern := RegEx.create_from_string('^get_tree\\(\\)\\.change_scene_to_file\\("([^"]+)"\\)$')
	var index := 0
	while index < levels.size():
		for obj in levels[index].objects + levels[index].controllers:
			if not obj.has("script"):
				continue
			for line in obj.script.source.split("\n"):
				var found := pattern.search(line.get_slice("#", 0).strip_edges())
				if not found:
					continue
				var path := found.get_string(1)
				if path in paths:
					continue
				if paths.size() >= 8 or not path.begins_with("res://") or not path.ends_with(".tscn") or path.simplify_path() != path:
					errors.append("Use ate 8 cenas .tscn com caminhos res:// canonicos.")
					return levels
				var scene := load(path) as PackedScene
				if not scene:
					errors.append("Cena ausente: " + path)
					return levels
				var instance := scene.instantiate()
				if not instance:
					errors.append("Cena invalida: " + path)
					return levels
				var exporter = get_script().new()
				levels.append(exporter.extract(instance))
				errors.append_array(exporter.errors)
				paths.append(path)
				instance.free()
		index += 1
	return levels


static func is_canvas(root: Node) -> bool:
	# A árvore APP1 coordena os sinais entre mundos.
	for kind in ["RigidBody3D", "Joint3D", "RayCast3D", "ShapeCast3D", "SpringArm3D", "SoftBody3D", "PhysicalBoneSimulator3D", "PhysicalBone3D", "AnimatableBody3D", "CollisionObject2D"]:
		if root.is_class(kind) or not root.find_children("*",kind,true,false).is_empty():
			return true
	return root is CanvasItem or (root.get_class() == "Node"
		and root.find_children("*", "Node3D", true, false).is_empty()
		and not root.find_children("*", "CanvasItem", true, false).is_empty())


# Conservar nomes ja validos. A pasta da placa precisa ser ASCII e curta.
static func _project_hook(root: Node) -> bool:
	return not root.scene_file_path.is_empty() and root.scene_file_path == ProjectSettings.get_setting("application/run/main_scene", "") and FileAccess.file_exists("res://c3d.export.gd")


static func app_name(root: Node, native := false) -> String:
	if _project_hook(root):
		return "N" + RegEx.create_from_string("[^A-Za-z0-9]").sub(str(ProjectSettings.get_setting("application/config/name","Game")),"",true).left(23)
	if native or is_canvas(root):
		var title := str(ProjectSettings.get_setting("application/config/name","Game"))
		return ("N" if native else "G") + RegEx.create_from_string("[^A-Za-z0-9]").sub(title,"",true).left(23)
	var original := str(root.name)
	if RegEx.create_from_string("^[A-Za-z][A-Za-z0-9]{0,23}$").search(original):
		return original
	var clean := RegEx.create_from_string("[^A-Za-z0-9]").sub(original, "", true)
	return "G" + clean.left(15) + ("%08x" % original.hash())


static func local_tool(variable: String) -> String:
	var value := OS.get_environment(variable)
	if value.is_empty() and Engine.is_editor_hint():
		var settings := EditorInterface.get_editor_settings()
		var key := "c3d/tools/" + variable.to_lower()
		if settings.has_setting(key):
			value = settings.get_setting(key)
	return value


# Portas das Guition S31 ao alcance do celerctl, para preencher o dialogo de
# deploy. Rodar fora da thread do editor: o celerctl pode levar alguns segundos.
static func detect_devices() -> PackedStringArray:
	var folder := local_tool("C3D_ROOT")
	if folder.is_empty():
		folder = ProjectSettings.globalize_path("res://").path_join("../..").simplify_path()
	var python := folder.path_join(".venv/bin/python")
	var output: Array = []
	var script := folder.path_join("platforms/godot/export.py")
	if not FileAccess.file_exists(script) or OS.execute(python if FileAccess.file_exists(python) else "python3",
			[script, "--devices"], output, false) != 0:
		return PackedStringArray()
	var ports := PackedStringArray()
	for line in str(output[0]).split("\n"):
		var port := line.strip_edges()
		if not port.is_empty() and not port.begins_with("C3D:"):
			ports.append(port)
	return ports


static func project_options() -> Dictionary:
	if not FileAccess.file_exists(OPTIONS_FILE):
		return {}
	var json := JSON.new()
	if json.parse(FileAccess.get_file_as_string(OPTIONS_FILE)) == OK and json.data is Dictionary:
		if json.data.get("version") == 1 and json.data.get("runtime", "default") in ["default", "physics2d", "app1"]:
			return json.data
	return {"error": "Confira o formato e a versão de c3d.export.json."}


# Keep the canvas/Bullet pipeline for mixed physics. A plain 3D scene
# compiles its addon controllers and rasterizer into one APP1 entry.
func _has_addons(node: Node) -> bool:
	if (node is Node3D and bridge.accepts(node)) or gameplay.uses_addon(node) or gameplay.script_path(node) == Limbo.CREATURE:
		return true
	for child in node.get_children():
		if _has_addons(child):
			return true
	return false


func _canvas_profile(root: Node, addons: bool) -> bool:
	if is_canvas(root) or root is CanvasLayer:
		return true
	return not addons and (root is CharacterBody3D or not root.find_children("*","CharacterBody3D",true,false).is_empty())


func deployment_name(root: Node) -> String:
	var addons := _has_addons(root)
	return app_name(root, _canvas_profile(root, addons))


func build(root: Node, preview: bool, port := "", milliseconds := 0, destination := "", store := false, check := false) -> bool:
	var options := project_options()
	if options.has("error"):
		report = options.error
		push_error(report)
		return false
	var folder := local_tool("C3D_ROOT")
	if folder.is_empty():
		folder = ProjectSettings.globalize_path("res://").path_join("../..").simplify_path()
	var hook := _project_hook(root)
	var canvas := not hook and _canvas_profile(root, _has_addons(root))
	runtime = "APP1 nativo em C++" if canvas else "APP1 nativo em C++ com controlador 3D C3D"
	var builder := folder.path_join("platforms/godot/build2d.py" if canvas else "platforms/godot/build.py")
	if not FileAccess.file_exists(builder):
		push_error("C3D: defina C3D_ROOT com o caminho da C3D.")
		return false
	var args := PackedStringArray([builder])
	var report_path := OS.get_environment("C3D_REPORT")
	var file: FileAccess
	if canvas:
		var gdnc := local_tool("GDNC")
		if not gdnc.is_empty():
			args.append_array(["--gdnc", gdnc])
		if root.scene_file_path.is_empty() or (Engine.is_editor_hint() and EditorInterface.get_unsaved_scenes().size() > 0):
			push_error("C3D: salve as cenas antes de exportar o layout 2D.")
			return false
		args.append_array([ProjectSettings.globalize_path("res://"),root.scene_file_path,"--godot",OS.get_executable_path()])
	else:
		var monitor := ErrorMonitor.new()
		OS.add_logger(monitor)
		var levels: Array = []
		if hook:
			var script = load("res://c3d.export.gd")
			var adapter = script.new() if script and script.can_instantiate() else null
			var level = adapter.capture(root, self) if adapter and adapter.has_method("capture") else null
			if level is Dictionary and level.has("objects"):
				levels.append(level)
			else:
				errors.append("c3d.export.gd: capture precisa devolver uma cena C3D.")
		else:
			levels = _levels(root)
		OS.remove_logger(monitor)
		if monitor.failed:
			errors.append("C3D: erro ao ler a cena. Confira o log.")
		if not errors.is_empty():
			push_error("\n".join(errors))
			return false
		file = FileAccess.create_temp(FileAccess.WRITE, "c3d", "json")
		if not file:
			push_error("C3D: erro ao criar arquivo temporario.")
			return false
		var game: bool = "game" in ProjectSettings.get_setting("application/config/tags", PackedStringArray())
		# adaptive: false desliga a resolucao adaptativa; um objeto ajusta os limites.
		# A CLI apaga o arquivo na copia temporaria e passa a opcao pelo ambiente.
		var adaptive: Variant = options.get("adaptive", {})
		if OS.has_environment("C3D_ADAPTIVE"):
			adaptive = JSON.parse_string(OS.get_environment("C3D_ADAPTIVE"))
		file.store_string(JSON.stringify({"name": app_name(root), "levels": levels, "game": game, "app1": true,
			"adaptive": adaptive}, "", true, true))
		file.flush()
		args.append(file.get_path_absolute())
		if not report_path.is_empty():
			args.append_array(["--report", report_path])
	if check:
		args.append("--check")
	elif preview:
		args.append_array(["--preview", "--ms", str(milliseconds)])
		var name_ := app_name(root, canvas)
		preview_path = folder.path_join("build/godot/%s.png" % ("G" + name_.substr(1) if canvas else name_))
	if not port.is_empty():
		args.append_array(["--deploy", port])
	if destination:
		args.append_array(["--s31-zip",destination])
		if store:
			args.append("--store-zip")
	if not report_path.is_empty():
		# Erros, avisos e runtime ja sao conhecidos. O Python funde otimizacoes e
		# medidas no mesmo arquivo: ele preserva os inteiros que o JSON do Godot nao.
		# A primeira gravacao descarta o relatorio de uma execucao anterior.
		_write_report(report_path, check, preview, true)
	var log: Array = []
	var python := folder.path_join(".venv/bin/python")
	var status := OS.execute(python if FileAccess.file_exists(python) else "python3", args, log, true)
	report = "C3D RUNTIME: " + runtime + "\n" + "".join(log).strip_edges()
	if status != 0:
		push_error("C3D: falha na exportacao. " + report)
		if not report_path.is_empty():
			_write_report(report_path, check, preview)
		return false
	if not warnings.is_empty():
		report += "\nC3D AVISOS: %d perdas na S31\n" % warnings.size() + "\n".join(warnings)
	if not report_path.is_empty() and canvas:
		_write_report(report_path, check, preview)
	print(report)
	return true


var runtime := ""


# O Python grava otimizacoes e medidas; aqui entram erros, avisos e o runtime.
func _write_report(path: String, check: bool, preview: bool, fresh: bool = false) -> void:
	var data := {}
	if FileAccess.file_exists(path) and not fresh:
		var json := JSON.new()
		if json.parse(FileAccess.get_file_as_string(path)) == OK and json.data is Dictionary:
			data = json.data
	var merged := {"name": ProjectSettings.get_setting("application/config/name", "Game"), "runtime": runtime,
		"errors": Array(errors), "warnings": Array(warnings), "check": check, "preview": preview,
		"log": report if not report.is_empty() else ""}
	# O Python grava os diagnosticos do perfil 2D e os limites do 3D: juntar, nao substituir.
	for key in ["errors", "warnings"]:
		var known: Array = data.get(key, [])
		for item in merged[key]:
			if not known.has(item):
				known.append(item)
		merged[key] = known
	data.merge(merged, true)
	var out := FileAccess.open(path, FileAccess.WRITE)
	if out:
		out.store_string(JSON.stringify(data, "\t") + "\n")
