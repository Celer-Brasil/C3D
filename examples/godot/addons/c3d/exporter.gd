@tool
extends RefCounted

# O carregador pode devolver PackedScene mesmo com dependencias ausentes.
class ErrorMonitor extends Logger:
	var failed := false

	func _log_error(_function: String, _file: String, _line: int, _code: String, _reason: String,
			_notify: bool, kind: int, _traces: Array[ScriptBacktrace]) -> void:
		if kind != ERROR_TYPE_WARNING:
			failed = true


const SkinExport = preload("skin.gd")
var skins: Dictionary = {}
var animation := preload("animation.gd").new()
var physics := preload("physics.gd").new()
var textures: Array[String] = []
var texture_ids: Dictionary = {}
var surroundings: Dictionary = {}
var static_triangles := 0
var scenery: Array[Dictionary] = []
var groups: Array[Dictionary] = []
var meshes: Array[MeshInstance3D] = []
var transforms: Array[Transform3D] = []
var preview_path: String
var objects: Array[Dictionary] = []
var timers: Array[Dictionary] = []
var links: Array[Dictionary] = []
var sources: Dictionary = {}
var presentation := preload("presentation.gd").new()
var follow: Dictionary = {}
var lights: Array[Dictionary] = []
var cameras: Array[Dictionary] = []
var errors: PackedStringArray = []


# Godot olha para -Z, com Y para cima. C3D olha para +X, com Z para cima.
func _xyz(v: Vector3) -> Array:
	return [-v.z, -v.x, v.y]


func _texture(surface: Dictionary, mat: BaseMaterial3D, arrays: Array, path: String) -> void:
	var tex := mat.albedo_texture
	if not tex:
		return
	if arrays[Mesh.ARRAY_TEX_UV] == null or mat.uv1_triplanar:
		errors.append(path + ": forneca UV1 sem projecao triplanar.")
		return
	if not texture_ids.has(tex):
		var image := tex.get_image()
		if not image or image.is_empty() or (image.is_compressed() and image.decompress() != OK):
			errors.append(path + ": textura indisponivel. Reimporte como Lossless.")
			return
		var factor := minf(1.0, 128.0 / maxi(image.get_width(), image.get_height()))
		if factor < 1:
			image.resize(maxi(1, roundi(image.get_width() * factor)), maxi(1, roundi(image.get_height() * factor)), Image.INTERPOLATE_LANCZOS)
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
	var surfaces: Array[Dictionary] = []
	for i in mesh.get_surface_count():
		if mesh is ArrayMesh and mesh.surface_get_primitive_type(i) != Mesh.PRIMITIVE_TRIANGLES:
			errors.append(path + ": use triangulos.")
			return
		var material := node.get_active_material(i)
		var color := Color.WHITE
		var double_sided := false
		var unshaded := false
		var emission := Color(0, 0, 0, 0)
		if material:
			var mat := material as BaseMaterial3D
			if not mat or mat.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED \
					or mat.cull_mode == BaseMaterial3D.CULL_FRONT or mat.emission_texture:
				errors.append(path + ": use cor de albedo opaca, sem shader personalizado.")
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
		if arrays[Mesh.ARRAY_BONES] != null:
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
			push_warning("%s: %d vertices com varios pesos. Usando o osso dominante." % [path, skin.mixed])
		skins[node] = skin
	elif node.skin:
		errors.append(path + ": Skin sem pesos.")
		return
	meshes.append(node)
	transforms.append(world)
	objects.append({"path": path, "at": _xyz(world.origin), "surfaces": surfaces})


# A malha temporaria usa o mesmo caminho de material, UV e orientacao de um GLB.
func _piece(proxy: MeshInstance3D, world: Transform3D, path: String, tint := Color.WHITE) -> void:
	var before := objects.size()
	_mesh(proxy, world, path, tint, true)
	if objects.size() > before:
		var piece := objects.pop_back()
		for surface in piece.surfaces:
			static_triangles += int(surface.indices.size() / 3.0)
		if static_triangles > 4000:
			errors.append(path + ": limite de 4000 triangulos por cena.")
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
	if values.size() != stride * data.instance_count or count > 4000:
		errors.append(path + ": confira o buffer salvo e o limite de 4000 triangulos.")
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
	elif env.background_mode != Environment.BG_CLEAR_COLOR:
		push_warning(path + ": use fundo Color para exportar a cor do ceu.")
	match env.ambient_light_source:
		Environment.AMBIENT_SOURCE_COLOR:
			var ambient := env.ambient_light_color * env.ambient_light_energy
			surroundings.ambient = ambient.clamp().to_rgba32() >> 8
		Environment.AMBIENT_SOURCE_DISABLED:
			surroundings.ambient = 0
		_:
			push_warning(path + ": para controlar a luz ambiente use Color ou Disabled.")


func _visit(node: Node, parent: Transform3D, path: String) -> void:
	var world := Transform3D.IDENTITY
	if node is Node3D:
		if not node.visible:
			return
		world = node.transform if node.top_level else parent * node.transform
	if node.get_script() and (not node.get_script() is GDScript or not (node is MeshInstance3D or node is CharacterBody3D)):
		errors.append(path + ": GDScript requer MeshInstance3D ou CharacterBody3D.")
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
		_mesh(node, world, path)
	elif node is Camera3D:
		if node.get_parent() is CharacterBody3D and not node.top_level:
			follow[path] = node.get_parent()
		var basis := world.basis.orthonormalized()
		cameras.append({"path": path, "current": node.current, "eye": _xyz(world.origin),
			"forward": _xyz(-basis.z), "fov": node.fov, "vertical": node.keep_aspect == Camera3D.KEEP_HEIGHT,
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
		push_warning(path + ": ignorando " + node.get_class())
	for child in node.get_children():
		_visit(child, world, path + "/" + str(child.name))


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
			if mesh.get_script() or info.slot >= 0 or not transforms[i].origin.is_equal_approx(info.center):
				errors.append(objects[i].path + ": centralize uma unica malha e coloque o script no personagem.")
			info.slot = i
			objects[i].merge({"radius": info.radius, "height": info.height,
				"layer": actor.collision_layer, "mask": actor.collision_mask})
		var script := owner_node.get_script() as GDScript
		if not script:
			continue
		var parent := owner_node.get_parent_node_3d()
		var parent_basis: Basis = Basis.IDENTITY
		while parent and not owner_node.top_level:
			parent_basis = parent.basis * parent_basis
			if parent.top_level:
				break
			parent = parent.get_parent_node_3d()
		# O editor usa placeholders para scripts comuns (sem @tool).
		if not parent_basis.is_equal_approx(Basis.IDENTITY) or (not clip.is_empty() and not skins.has(mesh)) \
				or (not Engine.is_editor_hint() and not script.can_instantiate()):
			errors.append(objects[i].path + ": confira o script, use pai sem rotacao/escala e separe a animacao.")
			continue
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
				if not transforms[i].basis.is_equal_approx(Basis.IDENTITY):
					errors.append(objects[i].path + ": pai de instancia requer base sem escala ou rotacao.")
				templates[prop.name] = _template(owner_node.get(prop.name), objects[i].path + "/" + str(prop.name))
		var offset := owner_node.position - transforms[i].origin
		var path := str(root.name)
		if root != owner_node:
			path += "/" + str(root.get_path_to(owner_node))
		sources[owner_node] = path
		objects[i].script = {"templates": templates, "file": script.resource_path, "source": script.source_code,
			"params": params, "path": path, "offset": [offset.x, offset.y, offset.z]}
	var emitters: Array[Dictionary] = []
	# So mover objetos estaticos. O indice definitivo alimenta sensores e cameras.
	for group in groups:
		if not errors.is_empty():
			break
		var ancestor: Node3D = group.node
		while ancestor:
			if ancestor is CharacterBody3D or ancestor.get_script() or animation.tracks.has(ancestor):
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
				var emitter := objects.pop_back()
				meshes.pop_back()
				transforms.pop_back()
				emitter.particles = data.particles
				emitters.append(emitter)
			proxy.free()
	if not scenery.is_empty() or objects.size() > 20:
		var active: Array[Dictionary] = []
		for i in objects.size():
			var obj := objects[i]
			if obj.has("script") or obj.has("clip") or obj.has("radius"):
				for actor in physics.actors:
					if physics.actors[actor].slot == i:
						physics.actors[actor].slot = active.size()
				active.append(obj)
			else:
				scenery.append(obj)
		objects = active
	objects.append_array(emitters)
	for camera in cameras:
		if follow.has(camera.path):
			var actor = follow[camera.path]
			if physics.actors.has(actor):
				camera.follow = physics.actors[actor].slot
	physics.finish()
	errors.append_array(physics.errors)
	errors.append_array(presentation.errors)
	errors.append_array(animation.errors)


func extract(root: Node) -> Dictionary:
	_visit(root, Transform3D.IDENTITY, str(root.name))
	_behaviors(root)
	_connections(root)
	return {"name": str(root.name), "file": root.scene_file_path, "objects": objects, "scenery": scenery,
		"events": {"timers": timers, "areas": physics.areas, "links": links,
			"hud": presentation.hud, "audio": presentation.audio},
		"environment": surroundings, "lights": lights, "cameras": cameras, "textures": textures, "solids": physics.solids}


# Apenas destinos literais. Cada arquivo entra uma vez, inclusive em ciclos.
func _levels(root: Node) -> Array[Dictionary]:
	var levels: Array[Dictionary] = [extract(root)]
	var paths := [root.scene_file_path]
	var pattern := RegEx.create_from_string('^get_tree\\(\\)\\.change_scene_to_file\\("([^"]+)"\\)$')
	var index := 0
	while index < levels.size():
		for obj in levels[index].objects:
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


func build(root: Node, preview: bool, port := "", milliseconds := 0, destination := "", store := false) -> bool:
	var monitor := ErrorMonitor.new()
	OS.add_logger(monitor)
	var levels := _levels(root)
	OS.remove_logger(monitor)
	if monitor.failed:
		errors.append("C3D: erro ao ler a cena. Confira o log.")
	if not errors.is_empty():
		push_error("\n".join(errors))
		return false
	var folder := OS.get_environment("C3D_ROOT")
	if folder.is_empty():
		folder = ProjectSettings.globalize_path("res://").path_join("../..").simplify_path()
	var builder := folder.path_join("platforms/godot/build.py")
	if not FileAccess.file_exists(builder):
		push_error("C3D: defina C3D_ROOT com o caminho da C3D.")
		return false
	var file := FileAccess.create_temp(FileAccess.WRITE, "c3d", "json")
	if not file:
		push_error("C3D: erro ao criar arquivo temporario.")
		return false
	file.store_string(JSON.stringify({"name": str(root.name), "levels": levels}, "", true, true))
	file.flush()
	var args := PackedStringArray([builder, file.get_path_absolute()])
	if preview:
		args.append_array(["--preview", "--ms", str(milliseconds)])
		preview_path = folder.path_join("build/godot/%s.png" % root.name)
	if not port.is_empty():
		args.append_array(["--deploy", port])
	if destination:
		args.append_array(["--s31-zip",destination])
		if store:
			args.append("--store-zip")
	var log: Array = []
	var python := folder.path_join(".venv/bin/python")
	var status := OS.execute(python if FileAccess.file_exists(python) else "python3", args, log, true)
	if status != 0:
		push_error("C3D: falha na exportacao. " + "".join(log))
		return false
	print("".join(log))
	return true
