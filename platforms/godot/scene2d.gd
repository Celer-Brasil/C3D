extends SceneTree
# Executado em outro processo. O Godot resolve UID, herança, temas e layout.
# Desligar scripts e autostart antes de montar a árvore de layout.
var data := {"scenes": {}, "scripts": {}, "globals": {}, "images": [], "icons": {}, "textures": {}, "aliases": {}}
var paths: Array[String] = []
var errors: Array[String] = []
var viewport: SubViewport
var spatial
var templates := {}
var moving_meshes := {}
var button_groups := {}


func _initialize() -> void:
	call_deferred("_extract")


func _queue(path: String) -> void:
	var actual := path
	if path.begins_with("uid://"):
		actual = ResourceUID.get_id_path(ResourceUID.text_to_id(path))
		data.aliases[path] = actual
	if actual.get_extension().to_lower() in ["png","svg","webp","jpg","jpeg"]:
		data.textures[path] = _image(load(actual) as Texture2D)
	elif actual not in paths:
		paths.append(actual)


func _script(script: GDScript) -> String:
	var path := script.resource_path
	if not data.scripts.has(path):
		data.scripts[path] = script.source_code
		if OS.get_cmdline_user_args().has("--native-app") and "enum" in script.source_code:
			# Keep the values resolved by Godot, including explicit assignments.
			var constants := script.get_script_constant_map()
			var names := RegEx.create_from_string("(?m)^enum\\s+(\\w+)\\s*\\{")
			for match_enum in names.search_all(script.source_code):
				var key := match_enum.get_string(1)
				if constants.get(key) is Dictionary:
					if not data.has("script_enums"):
						data.script_enums = {}
					if not data.script_enums.has(path):
						data.script_enums[path] = {}
					data.script_enums[path][key] = constants[key]
		var pattern := RegEx.create_from_string("""(?:change_scene_to_file|preload)\\(\\s*["']([^"']+)["']""")
		for found in pattern.search_all(script.source_code):
			var ref := found.get_string(1)
			_queue(ref)
			if found.get_string().begins_with("preload"):
				templates[data.aliases.get(ref, ref)] = true
	return path


func _image(texture: Texture2D) -> int:
	if not texture:
		return -1
	var img := texture.get_image()
	if not img or img.is_empty():
		errors.append("Textura ilegível: " + texture.resource_path)
		return -1
	return _store(img)


# Uma imagem a mais no atlas, sem repetir PNGs iguais.
func _store(img: Image) -> int:
	var png := Marshalls.raw_to_base64(img.save_png_to_buffer())
	if png not in data.images:
		data.images.append(png)
	return data.images.find(png)


func _sound(stream: AudioStream) -> int:
	if not stream:
		return 0
	if not data.has("sounds"):
		data.sounds = {}
	var path := stream.resource_path if stream.resource_path else "local:" + str(stream.get_instance_id())
	if path in data.sounds:
		return data.sounds[path].id
	var entry := {"id": data.sounds.size() + 1}
	data.sounds[path] = entry
	if stream is AudioStreamRandomizer:
		entry.choices = []
		entry.mode = stream.playback_mode
		entry.pitch = stream.random_pitch
		entry.volume = stream.random_volume_offset_db
		for i in stream.streams_count:
			var child: AudioStream = stream.get_stream(i)
			if not child or child is AudioStreamRandomizer:
				errors.append(path + ": AudioStreamRandomizer requer amostras simples")
				continue
			entry.choices.append([_sound(child), stream.get_stream_probability_weight(i)])
	elif stream is AudioStreamOggVorbis:
		entry.loop = stream.loop
		entry.begin = stream.loop_offset
	elif stream is AudioStreamWAV:
		if stream.loop_mode not in [AudioStreamWAV.LOOP_DISABLED, AudioStreamWAV.LOOP_FORWARD]:
			errors.append(path + ": WAV com repetição reversa sem suporte")
		entry.loop = stream.loop_mode == AudioStreamWAV.LOOP_FORWARD
		entry.begin = float(stream.loop_begin) / stream.mix_rate
		entry.end = float(stream.loop_end) / stream.mix_rate
		# O perfil ES5 toca efeitos curtos com System.playWav; o APP1 tem o proprio banco.
		# A importacao padrao do Godot 4 comprime em QOA: o PCM sai do arquivo original.
		if not OS.get_cmdline_user_args().has("--native-app"):
			var source: AudioStreamWAV = stream
			if source.format != AudioStreamWAV.FORMAT_16_BITS and source.resource_path.get_extension().to_lower() == "wav":
				source = AudioStreamWAV.load_from_file(ProjectSettings.globalize_path(source.resource_path))
			if source.format == AudioStreamWAV.FORMAT_16_BITS:
				entry.pcm = Marshalls.raw_to_base64(source.data)
				entry.rate = source.mix_rate
				entry.channels = 2 if source.stereo else 1
	else:
		errors.append(path + ": formato de áudio sem suporte " + stream.get_class())
	return entry.id


func _audio(node: Node, item: Dictionary) -> void:
	if node is AudioListener3D:
		item.listener = node.current
		return
	if not (node is AudioStreamPlayer or node is AudioStreamPlayer3D):
		return
	if not data.has("buses"):
		data.buses = []
		for i in AudioServer.bus_count:
			var parent := AudioServer.get_bus_index(AudioServer.get_bus_send(i)) if i else -1
			data.buses.append({"name": str(AudioServer.get_bus_name(i)),
				"send": (parent if parent >= 0 and parent < i else 0) if i else -1,
				"gain": AudioServer.get_bus_volume_linear(i), "mute": AudioServer.is_bus_mute(i)})
	var bus := maxi(0, AudioServer.get_bus_index(node.bus))
	item.sound = {"id": _sound(node.stream), "autoplay": node.autoplay, "bus": bus,
		"volume": node.volume_db, "pitch": node.pitch_scale, "polyphony": node.max_polyphony}
	if node is AudioStreamPlayer3D:
		item.sound.unit = node.unit_size
		item.sound.max_distance = node.max_distance
		item.sound.attenuation = node.attenuation_model
		item.sound.max_db = node.max_db


func _sky_material(mat: ProceduralSkyMaterial) -> int:
	if not data.has("sky_materials"):
		data.sky_materials = {}
	var key := mat.resource_path if mat.resource_path else "local:" + str(mat.get_instance_id())
	if data.sky_materials.has(key):
		return data.sky_materials[key].id
	if mat.sky_cover:
		errors.append(key + ": ProceduralSkyMaterial com sky_cover sem suporte")
	var colors := []
	# Sample more densely around the horizon, where the derivative is largest.
	for sky in [true, false]:
		var pole := (mat.sky_top_color if sky else mat.ground_bottom_color).srgb_to_linear()
		var horizon := (mat.sky_horizon_color if sky else mat.ground_horizon_color).srgb_to_linear()
		var curve := mat.sky_curve if sky else mat.ground_curve
		var energy := mat.sky_energy_multiplier if sky else mat.ground_energy_multiplier
		for i in 65:
			var vertical := i * i / 4096.0
			var mix_value := pow(1.0 - vertical, 1.0 / maxf(curve, 0.00001))
			var rgb := (pole.lerp(horizon, mix_value) * energy).linear_to_srgb()
			colors.append(rgb.clamp().to_rgba32() >> 8)
	var id: int = data.sky_materials.size() + 1
	data.sky_materials[key] = {"id":id, "colors":colors}
	return id


func _touch_image(texture: Texture2D) -> int:
	if texture is CanvasTexture:
		if texture.diffuse_texture:
			return _image(texture.diffuse_texture)
		var img := Image.create(1, 1, false, Image.FORMAT_RGBA8)
		img.fill(Color.WHITE)
		return _image(ImageTexture.create_from_image(img))
	return _image(texture)


func _touch_button(node: TouchScreenButton, item: Dictionary) -> void:
	if node.bitmask or node.rotation or node.scale.x <= 0 or node.scale.y <= 0:
		errors.append(item.path + ": use TouchScreenButton sem rotação ou máscara, com escala positiva")
		return
	var size := node.texture_normal.get_size() if node.texture_normal else Vector2.ZERO
	var center := size * 0.5
	var half := center
	var circle := node.shape is CircleShape2D
	if node.shape:
		if not node.shape_centered:
			center = Vector2.ZERO
		if circle:
			half = Vector2.ONE * node.shape.radius
		elif node.shape is RectangleShape2D:
			half = node.shape.size * 0.5
		else:
			errors.append(item.path + ": use forma circular ou retangular no TouchScreenButton")
			return
	center *= node.scale
	half *= node.scale
	item.touch_area = [center.x, center.y, half.x, half.y, node.scale.x, node.scale.y, int(circle)]
	item.action = str(node.action)
	item.passby_press = node.passby_press
	item.image = _touch_image(node.texture_normal)
	item.texture_pressed = _touch_image(node.texture_pressed)


func _font(label: Label) -> Dictionary:
	var font := label.get_theme_font("font")
	var cfg := ConfigFile.new()
	var path := font.resource_path
	if path.ends_with(".png") and cfg.load(path + ".import") == OK:
		var ranges: PackedStringArray = cfg.get_value("params", "character_ranges", PackedStringArray())
		if ranges.size() == 1:
			var image := Image.new()
			image.load_png_from_buffer(FileAccess.get_file_as_bytes(path))
			if image:
				return {"image": _image(ImageTexture.create_from_image(image)),
					"cols": cfg.get_value("params","columns"), "rows": cfg.get_value("params","rows"),
					"first": ranges[0].get_slice("-",0).hex_to_int()}
	return {}


func _v(v: Vector2) -> Array:
	return [v.x, v.y]


func _settings() -> void:
	if not data.has("physics2d"):
		var gravity: Vector2 = ProjectSettings.get_setting("physics/2d/default_gravity_vector")
		data.physics2d = {
			"gravity": _v(gravity * float(ProjectSettings.get_setting("physics/2d/default_gravity"))),
			"constraint_bias2": ProjectSettings.get_setting("physics/2d/solver/default_constraint_bias", 0.2),
			"solver_iterations": ProjectSettings.get_setting("physics/2d/solver/solver_iterations"),
			"solver_iterations3": ProjectSettings.get_setting("physics/3d/solver/solver_iterations"),
			"ticks": ProjectSettings.get_setting("physics/common/physics_ticks_per_second"),
			"steps": ProjectSettings.get_setting("physics/common/max_physics_steps_per_frame")
		}
		if ProjectSettings.get_setting_with_override("physics/3d/physics_engine") == "Jolt Physics":
			var prefix := "physics/jolt_physics_3d/"
			var steps := int(ProjectSettings.get_setting(prefix + "simulation/position_steps", 2))
			var beta := float(ProjectSettings.get_setting(prefix + "simulation/baumgarte_stabilization_factor", 0.2))
			data.physics2d.solver_iterations3 = ProjectSettings.get_setting(prefix + "simulation/velocity_steps", 10)
			data.physics2d.jolt = {
				"steps": steps, "bias": beta,
				"projection": 1.0 - pow(1.0 - beta, steps),
				"faces": ProjectSettings.get_setting(prefix + "queries/enable_ray_cast_face_index", false)
			}

func _collision(node: Node2D, item: Dictionary) -> void:
	_settings()
	data.uses_2d = true
	if node is RayCast2D or node is ShapeCast2D:
		data.box2d = true
		item.target_position = _v(node.target_position)
		item.collision_mask = node.collision_mask
		item.enabled = node.enabled
		item.exclude_parent = node.exclude_parent
		item.collide_with_areas = node.collide_with_areas
		item.collide_with_bodies = node.collide_with_bodies
		if node is ShapeCast2D:
			item.max_results = node.max_results
			item.margin = node.margin
			var s = node.shape
			if s is RectangleShape2D:
				item.shape = {"type":"RectangleShape2D", "size":_v(s.size)}
				item.cast = {"kind":1, "half":_v(s.size*0.005)}
			elif s is CircleShape2D:
				item.shape = {"type":"CircleShape2D", "radius":s.radius}
				item.cast = {"kind":2, "half":[s.radius/100.0,0]}
			elif s is CapsuleShape2D:
				item.shape = {"type":"CapsuleShape2D","radius":s.radius,"height":s.height}
				item.cast = {"kind":3, "half":[s.radius/100.0,(s.height-2*s.radius)/100.0]}
			elif s is SegmentShape2D:
				item.shape = {"type":s.get_class(), "a":_v(s.a), "b":_v(s.b)}
				item.cast = {"kind":5}
			elif s is ConvexPolygonShape2D or s is ConcavePolygonShape2D:
				var convex := s is ConvexPolygonShape2D
				var points: PackedVector2Array = s.points if convex else s.segments
				if points.size() > (255 if convex else 4096):
					errors.append(item.path + ": excesso de vértices em ShapeCast2D")
				var key := "points" if convex else "segments"
				item.shape = {"type":s.get_class()}
				item.shape[key] = []
				for point in points:
					item.shape[key].append(_v(point))
				item.cast = {"kind":5 if convex else 6}
			else:
				errors.append(item.path + ": forma de ShapeCast2D sem suporte")
		else:
			item.hit_from_inside = node.hit_from_inside
		return
	if node is Joint2D:
		data.box2d = true
		item.a = str(node.node_a)
		item.b = str(node.node_b)
		item.collide = not node.disable_collision
		item.joint_bias = node.bias
		var bone := node.get_parent()
		if bone is PhysicalBone2D and bone.auto_configure_joint and bone.get_parent() is PhysicalBone2D and bone.get_joint() == node:
			item.a = "../.."
			item.b = ".."
		if (item.a and not node.get_node_or_null(item.a)) or (item.b and not node.get_node_or_null(item.b)):
			errors.append(item.path + ": corpo da junta não encontrado")
		if node is PinJoint2D:
			item.joint = 1
			item.softness = node.softness
			item.limit = node.angular_limit_enabled
			item.low = node.angular_limit_lower
			item.high = node.angular_limit_upper
			item.motor = node.motor_enabled
			item.speed = node.motor_target_velocity
			item.impulse = 1000
		elif node is DampedSpringJoint2D:
			item.joint = 2
			item.rest_length = node.rest_length
			item.length = node.length
			item.low = node.stiffness
			item.high = node.damping
			item.speed = (node.rest_length if node.rest_length > 0 else node.length) / 100.0
		elif node is GrooveJoint2D:
			item.joint = 3
			item.length = node.length
			item.initial_offset = node.initial_offset
			item.low = -node.initial_offset / 100.0
			item.high = (node.length-node.initial_offset) / 100.0
		return
	if node is TileMapLayer:
		_tiles(node, item)
		return
	if node is CollisionPolygon2D:
		data.box2d = true
		item.disabled = node.disabled
		item.one_way_collision = node.one_way_collision
		item.one_way_collision_margin = node.one_way_collision_margin
		item.one_way_collision_direction = _v(node.one_way_collision_direction)
		item.build_mode = node.build_mode
		item.polygon = []
		for point in node.polygon:
			item.polygon.append(_v(point))
		var polygon: PackedVector2Array = node.polygon
		if node.build_mode == CollisionPolygon2D.BUILD_SEGMENTS:
			if polygon.size() < 2 or node.get_parent() is RigidBody2D:
				errors.append(item.path + ": segmentos requerem dois pontos e corpo não rígido")
			item.segments = []
			for i in polygon.size():
				item.segments.append_array([_v(polygon[i]),_v(polygon[(i+1)%polygon.size()])])
		else:
			var indices := Geometry2D.triangulate_polygon(polygon)
			item.parts = []
			if indices.is_empty():
				errors.append(item.path + ": polígono inválido")
			for i in range(0,indices.size(),3):
				item.parts.append([_v(polygon[indices[i]]),_v(polygon[indices[i+1]]),_v(polygon[indices[i+2]])])
		return
	if node is CollisionShape2D:
		item.debug_color = node.debug_color.to_html()
		item.disabled = node.disabled
		item.one_way_collision = node.one_way_collision
		item.one_way_collision_margin = node.one_way_collision_margin
		item.one_way_collision_direction = _v(node.one_way_collision_direction)
		if node.shape is WorldBoundaryShape2D:
			data.box2d = true
			if not node.get_parent() is StaticBody2D:
				errors.append(item.path + ": o limite requer corpo estático")
			item.shape = {"type":"WorldBoundaryShape2D","normal":_v(node.shape.normal),"distance":node.shape.distance}
			item.boundary = true
		elif node.shape is SeparationRayShape2D:
			data.box2d = true
			item.separation = true
			item.shape = {"type":"SeparationRayShape2D","length":node.shape.length,"slide_on_slope":node.shape.slide_on_slope}
		elif node.shape is RectangleShape2D:
			item.box = _v(node.shape.size / 2.0)
			item.shape = {"type":"RectangleShape2D", "size":_v(node.shape.size)}
		elif node.shape is CircleShape2D:
			item.radius = node.shape.radius
			item.shape = {"type":"CircleShape2D", "radius":node.shape.radius}
		elif node.shape is CapsuleShape2D:
			data.box2d = true
			item.capsule = [node.shape.radius, node.shape.height]
			item.shape = {"type":"CapsuleShape2D", "radius":node.shape.radius, "height":node.shape.height}
		elif node.shape is SegmentShape2D or node.shape is ConcavePolygonShape2D:
			data.box2d = true
			item.segments = []
			var segments = [node.shape.a,node.shape.b] if node.shape is SegmentShape2D else node.shape.segments
			if segments.is_empty() or segments.size()%2 or node.get_parent() is RigidBody2D:
				errors.append(item.path + ": segmentos precisam de pares de pontos em um corpo não rígido")
			for pt in segments:
				item.segments.append(_v(pt))
			if node.shape is SegmentShape2D:
				item.shape = {"type":"SegmentShape2D","a":_v(node.shape.a),"b":_v(node.shape.b)}
			else:
				item.shape = {"type":"ConcavePolygonShape2D","segments":item.segments}
		elif node.shape is ConvexPolygonShape2D:
			data.box2d = true
			# The hull is closed. Share one spoke between adjacent pieces so
			# each fixture uses at most eight vertices and no area overlaps.
			var hull := Geometry2D.convex_hull(node.shape.points)
			if hull.size() < 4:
				errors.append(item.path + ": polígono convexo degenerado")
				return
			hull.resize(hull.size()-1)
			item.shape = {"type":"ConvexPolygonShape2D","points":[]}
			for pt in node.shape.points:
				item.shape.points.append(_v(pt))
			item.parts = []
			for first in range(1, hull.size()-1, 6):
				var part := [_v(hull[0])]
				for j in range(first, mini(first+7, hull.size())):
					part.append(_v(hull[j]))
				item.parts.append(part)
		else:
			errors.append(item.path + ": forma 2D sem suporte")
		return
	item.collision_mask = node.collision_mask
	item.collision_layer = node.collision_layer
	item.pickable = node.input_pickable
	item.disable_mode = node.disable_mode
	item.collision_priority = node.collision_priority
	if node is StaticBody2D:
		item.constant_linear_velocity = _v(node.constant_linear_velocity)
		item.constant_angular_velocity = node.constant_angular_velocity
	if node is RigidBody2D or node is StaticBody2D:
		var mat: PhysicsMaterial = node.physics_material_override
		item.friction = mat.friction if mat else 1.0
		item.bounce = mat.bounce if mat else 0.0
		if mat:
			item.physics_material_override = {"friction":mat.friction,"bounce":mat.bounce,"rough":mat.rough,"absorbent":mat.absorbent}
	if node is RigidBody2D:
		data.box2d = true
		for key in ["mass", "gravity_scale", "angular_velocity", "lock_rotation", "can_sleep",
				"freeze", "contact_monitor", "max_contacts_reported", "constant_torque", "sleeping"]:
			item[key] = node.get(key)
		item.linear_velocity = _v(node.linear_velocity)
		item.constant_force = _v(node.constant_force)
		if node is PhysicalBone2D:
			item.simulate_physics = node.simulate_physics
			item.freeze = not node.simulate_physics
			item.bone2d_index = node.bone2d_index
			item.bone2d_nodepath = str(node.bone2d_nodepath)
			item.auto_configure_joint = node.auto_configure_joint
			item.follow_bone_when_simulating = node.follow_bone_when_simulating
		item.ccd = node.continuous_cd != 0
		item.linear_damp = node.linear_damp
		item.angular_damp = node.angular_damp
		item.damping = [node.linear_damp, node.angular_damp, node.linear_damp_mode, node.angular_damp_mode]
		if node.linear_damp_mode == 0:
			item.linear_damp += float(ProjectSettings.get_setting("physics/2d/default_linear_damp"))
		if node.angular_damp_mode == 0:
			item.angular_damp += float(ProjectSettings.get_setting("physics/2d/default_angular_damp"))
		for key in ["center_of_mass_mode", "custom_integrator", "lock_rotation", "continuous_cd", "linear_damp_mode", "angular_damp_mode", "freeze_mode"]:
			item[key] = node.get(key)
		item.center_of_mass = _v(node.center_of_mass)
		item.inertia = node.inertia
		item.default_damping = [ProjectSettings.get_setting("physics/2d/default_linear_damp"), ProjectSettings.get_setting("physics/2d/default_angular_damp")]
	if node is AnimatableBody2D:
		item.sync_to_physics = node.sync_to_physics
	if node is Area2D:
		item.audio_bus_name = str(node.audio_bus_name)
		item.audio_bus_override = node.audio_bus_override
		item.monitoring = node.monitoring
		item.monitorable = node.monitorable
		item.area_defaults = {
				"priority": node.priority, "modes": [node.gravity_space_override,
					node.linear_damp_space_override, node.angular_damp_space_override],
				"gravity": node.gravity, "point": node.gravity_point,
				"center": _v(node.gravity_point_center), "unit": node.gravity_point_unit_distance,
				"direction": _v(node.gravity_direction),
				"linear": node.linear_damp, "angular": node.angular_damp
			}
		if node.gravity_space_override or node.linear_damp_space_override or node.angular_damp_space_override:
			item.field = item.area_defaults
			data.box2d = true
	elif node is CharacterBody2D:
		item.velocity = _v(node.velocity)
		item.up_direction = _v(node.up_direction)
		item.motion_mode = node.motion_mode
		item.platform_on_leave = node.platform_on_leave
		item.platform_floor_layers = node.platform_floor_layers
		item.platform_wall_layers = node.platform_wall_layers
		item.wall_min_slide_angle = node.wall_min_slide_angle
		item.floor_constant_speed = node.floor_constant_speed
		item.floor_block_on_wall = node.floor_block_on_wall
		item.slide_on_ceiling = node.slide_on_ceiling
		item.floor_max_angle = node.floor_max_angle
		item.floor_snap_length = node.floor_snap_length
		item.floor_stop_on_slope = node.floor_stop_on_slope
		item.max_slides = node.max_slides
		item.safe_margin = node.safe_margin


func _tiles(node: TileMapLayer, item: Dictionary) -> void:
	var tiles := node.tile_set
	var rect := node.get_used_rect()
	if not tiles or rect.size == Vector2i.ZERO or not node.enabled:
		return
	var size := tiles.tile_size
	var pixels := rect.size * size
	if tiles.tile_shape != TileSet.TILE_SHAPE_SQUARE or pixels.x > 2048 or pixels.y > 2048:
		errors.append(item.path + ": use grade quadrada de até 2048 × 2048 pixels")
		return
	var layer := Image.create_empty(pixels.x, pixels.y, false, Image.FORMAT_RGBA8)
	var cache := {}
	var boxes := []
	for cell in node.get_used_cells():
		var id := node.get_cell_source_id(cell)
		var source := tiles.get_source(id) as TileSetAtlasSource
		var coord := node.get_cell_atlas_coords(cell)
		var tile := node.get_cell_tile_data(cell)
		if not source or not tile or node.get_cell_alternative_tile(cell) != 0 or source.get_tile_animation_frames_count(coord) > 1:
			errors.append(item.path + ": use tiles estáticos de atlas sem transformações")
			return
		if not cache.has(id):
			var tex := source.texture.get_image()
			if tex.is_compressed():
				tex.decompress()
			tex.convert(Image.FORMAT_RGBA8)
			cache[id] = tex
		var region := source.get_tile_texture_region(coord)
		if region.size != size or tile.texture_origin != Vector2i.ZERO:
			errors.append(item.path + ": a textura deve preencher uma célula")
			return
		layer.blit_rect(cache[id], region, (cell - rect.position) * size)
		if not node.collision_enabled:
			continue
		for index in tiles.get_physics_layers_count():
			for polygon in tile.get_collision_polygons_count(index):
				var points := tile.get_collision_polygon_points(index, polygon)
				var bounds := Rect2(points[0], Vector2.ZERO)
				for point in points:
					bounds = bounds.expand(point)
				if points.size() != 4 or not is_equal_approx(absf(_polygon_area(points)), bounds.get_area()):
					errors.append(item.path + ": a colisão do tile deve ser retangular")
					return
				var start := node.map_to_local(cell) + bounds.position
				boxes.append([start.x, start.y, bounds.size.x, bounds.size.y,
					tiles.get_physics_layer_collision_layer(index), tiles.get_physics_layer_collision_mask(index),
					tile.is_collision_polygon_one_way(index, polygon)])
	item.tile_boxes = boxes
	item.image = _image(ImageTexture.create_from_image(layer))
	item.offset = _v(Vector2(rect.position * size))


func _polygon_area(points: PackedVector2Array) -> float:
	var area := 0.0
	for i in points.size():
		area += points[i].cross(points[(i + 1) % points.size()])
	return area * 0.5


func _animation(player: AnimationPlayer, baked: Dictionary = {}) -> Dictionary:
	var clips := {}
	for key in player.get_animation_list():
		if key == "RESET":
			continue
		var clip := player.get_animation(key)
		var tracks := []
		if baked.has(key):
			clips[key] = {"length":clip.length, "loop":clip.loop_mode != 0, "tracks":tracks}
			continue
		for i in clip.get_track_count():
			if not clip.track_is_enabled(i):
				continue
			var path := clip.track_get_path(i)
			var prop := str(path.get_concatenated_subnames())
			var native := OS.get_cmdline_user_args().has("--native-app")
			if native and prop in ["rotation", "theme_override_colors/font_color", "theme_override_colors/font_outline_color"]:
				var root := player.get_node_or_null(player.root_node)
				var control := root.get_node_or_null(NodePath(path.get_concatenated_names())) if root else null
				if control is Label and prop == "rotation":
					data.label_rotation = true
				elif control is Label or control is Button:
					if prop == "theme_override_colors/font_color":
						prop = "font_ink"
					elif prop == "theme_override_colors/font_outline_color":
						prop = "outline_ink"
			if native and clip.track_get_type(i) in [Animation.TYPE_POSITION_3D,Animation.TYPE_ROTATION_3D]:
				var base := player.get_node_or_null(player.root_node)
				var target := base.get_node_or_null(path) if base else null
				if target is MeshInstance3D and moving_meshes.has(target) and clip.track_get_interpolation_type(i) == Animation.INTERPOLATION_LINEAR:
					var rotation := clip.track_get_type(i) == Animation.TYPE_ROTATION_3D
					var values := []
					var last := Vector3.ZERO
					for j in clip.track_get_key_count(i):
						var key_value = clip.track_get_key_value(i,j)
						var v: Vector3 = key_value.get_euler() if rotation else key_value
						if rotation and j:
							for axis in 3:
								v[axis] = last[axis] + wrapf(v[axis]-last[axis],-PI,PI)
						values.append([clip.track_get_key_time(i,j), [v.x,v.y,v.z], clip.track_get_key_transition(i,j)])
						last = v
					tracks.append([str(path),values,"rotation" if rotation else "position",false,clip.track_get_interpolation_loop_wrap(i)])
					continue
			var native_color := native and prop in ["modulate", "self_modulate", "font_ink", "outline_ink"]
			if native and clip.track_get_type(i) == Animation.TYPE_METHOD and clip.track_get_key_count(i) == 1 and clip.method_track_get_params(i,0).is_empty() and clip.loop_mode == Animation.LOOP_NONE:
				var method := str(clip.method_track_get_name(i,0))
				var action := "queue_free" if method == "queue_free" else "call:" + method
				tracks.append([str(path.get_concatenated_names()),[[clip.track_get_key_time(i,0),true]],action,true,false])
				continue
			var flag := native and prop in ["visible","playing","emitting"]
			var scalar := native and prop in ["omni_range", "scale", "transparency"]
			if scalar:
				var base := player.get_node_or_null(player.root_node)
				var target := base.get_node_or_null(NodePath(path.get_concatenated_names())) if base else null
				if prop == "scale":
					scalar = target is MeshInstance3D and target.get_parent() is RigidBody3D and target.scale.is_equal_approx(Vector3.ONE) and not target.top_level
				elif prop == "transparency":
					scalar = target is MeshInstance3D and target.mesh is QuadMesh and spatial.is_billboard(target)
				else:
					scalar = target is OmniLight3D
			if clip.track_get_type(i) != Animation.TYPE_VALUE or (not flag and not scalar and not native_color and prop not in ["modulate","position","rotation"]):
				errors.append(str(player.name) + ": trilha de animação 2D sem suporte " + str(path))
				continue
			var discrete := flag or clip.value_track_get_update_mode(i) == Animation.UPDATE_DISCRETE
			if native_color and clip.track_get_interpolation_type(i) == Animation.INTERPOLATION_NEAREST:
				discrete = true
			var keys := []
			for j in clip.track_get_key_count(i):
				var value = clip.track_get_key_value(i,j)
				if scalar:
					if not discrete and clip.track_get_interpolation_type(i) != Animation.INTERPOLATION_LINEAR:
						errors.append(str(player.name) + ": interpolação escalar sem suporte em " + str(path))
						break
					if prop == "scale":
						if not value is Vector3 or not value.is_equal_approx(Vector3.ONE * value.x) or value.x < 0:
							errors.append(str(player.name) + ": use escala uniforme não negativa em " + str(path))
							break
						value = value.x
				elif native_color:
					if not value is Color or (not discrete and clip.track_get_interpolation_type(i) != Animation.INTERPOLATION_LINEAR):
						errors.append(str(player.name) + ": interpolação de cor sem suporte em " + str(path))
						break
					value = value.to_abgr32()
					if prop in ["modulate", "self_modulate"]:
						data.modulation = true
				elif prop == "modulate":
					value = value.a
				elif value is Vector3:
					if clip.track_get_interpolation_type(i) != Animation.INTERPOLATION_LINEAR and clip.value_track_get_update_mode(i) != Animation.UPDATE_DISCRETE:
						errors.append(str(player.name) + ": interpolação 3D sem suporte em " + str(path))
						break
					value = [value.x, value.y, value.z]
				elif prop == "position":
					value = _v(value)
				keys.append([clip.track_get_key_time(i,j), value, clip.track_get_key_transition(i,j)])
			var path_name := str(path.get_concatenated_names())
			if keys:
				tracks.append([path_name, keys, "mesh_scale" if prop == "scale" else prop, discrete,
					clip.track_get_interpolation_loop_wrap(i)])
		clips[key] = {"length": clip.length, "loop": clip.loop_mode != 0, "tracks": tracks}
	return clips


func _index_mesh_tracks(scene: Node) -> void:
	# AnimationPlayer can occur after its targets in the packed tree.
	moving_meshes.clear()
	for player: AnimationPlayer in scene.find_children("*", "AnimationPlayer", true, false):
		var base := player.get_node_or_null(player.root_node)
		if not base:
			continue
		for name in player.get_animation_list():
			if name == "RESET":
				continue
			var clip := player.get_animation(name)
			for i in clip.get_track_count():
				if not clip.track_is_enabled(i):
					continue
				var path := clip.track_get_path(i)
				if clip.track_get_type(i) not in [Animation.TYPE_POSITION_3D,Animation.TYPE_ROTATION_3D] and (
						clip.track_get_type(i) != Animation.TYPE_VALUE or path.get_concatenated_subnames() not in ["position", "rotation"]):
					continue
				var target := base.get_node_or_null(NodePath(path.get_concatenated_names()))
				if target is MeshInstance3D and target.visible and target.mesh:
					moving_meshes[target] = true


func _read(node: Node, scene: Node, nodes: Array) -> Dictionary:
	var item := {"name": str(node.name), "type": node.get_class(), "children": [],
		"path": str(scene.get_path_to(node)), "unique": node.unique_name_in_owner}
	if node.process_mode != Node.PROCESS_MODE_INHERIT and OS.get_cmdline_user_args().has("--native-app"):
		item.process_mode = node.process_mode
	if node.owner and OS.get_cmdline_user_args().has("--native-app"):
		# Instanced scenes keep their own namespace even after flattening.
		item.owner_depth = node.get_path_to(node.owner).get_name_count()
	if node == scene and OS.get_cmdline_user_args().has("--native-app"):
		_index_mesh_tracks(scene)
	if moving_meshes.has(node):
		item.mesh_motion = true
	# No perfil ES5 os AudioStreamPlayer viram efeitos curtos; o resto do audio e do APP1.
	if node is AudioStreamPlayer and not OS.get_cmdline_user_args().has("--native-app"):
		_audio(node, item)
	nodes.append([node,item])
	if OS.get_cmdline_user_args().has("--native-app"):
		_audio(node, item)
		var meta := {}
		for mname in node.get_meta_list():
			var mval = node.get_meta(mname)
			if typeof(mval) in [TYPE_BOOL, TYPE_INT, TYPE_FLOAT, TYPE_STRING]:
				meta[str(mname)] = mval
			elif mval is Vector2:
				meta[str(mname)] = {"vec2": [mval.x, mval.y]}
			elif mval is Vector3:
				meta[str(mname)] = {"vec3": [mval.x, mval.y, mval.z]}
		if not meta.is_empty():
			item.meta = meta
	for group in node.get_groups():
		if not str(group).begins_with("_"):
			if not item.has("groups"):
				item.groups = []
			item.groups.append(str(group))
	if node is Node3D:
		if not spatial:
			spatial = preload("dynamics/spatial.gd").new()
		_settings()
		spatial.collect(node, item)
		if node is Label3D and OS.get_cmdline_user_args().has("--native-app"):
			item.text = node.text
			item.uppercase = node.uppercase
			item.align = node.horizontal_alignment
			item.valign = node.vertical_alignment
			item.font_size = node.font_size
			item.ink = node.modulate.to_html()
			item.outline = [node.outline_size, node.outline_modulate.to_html()]
			_native_font(node.font if node.font else ThemeDB.fallback_font, item)
			if not item.has("ui_font"):
				errors.append(item.path + ": Label3D requer FontFile")
	elif node is TouchScreenButton and OS.get_cmdline_user_args().has("--native-app"):
		_touch_button(node, item)
	elif node is CanvasLayer and OS.get_cmdline_user_args().has("--native-app"):
		if node.has_meta("c3d_atmosphere"):
			var fields: Variant = node.get_meta("c3d_atmosphere")
			var lamp_path: Variant = node.get_meta("c3d_lamp", null) if node.has_meta("c3d_lamp") else null
			var rain_node: CPUParticles2D = null
			for child in node.get_children():
				if child is CPUParticles2D and not rain_node:
					rain_node = child
			if fields is Dictionary and lamp_path is NodePath and rain_node:
				var actor := node.get_node_or_null(lamp_path)
				var speed := rain_node.direction.normalized() * rain_node.initial_velocity_min
				var atm := {
					"lamp": str(scene.get_path_to(actor)) if actor else "",
					"amount": rain_node.amount,
					"speed": speed.y,
					"slope": speed.x / speed.y if speed.y != 0 else 0.0,
					"color": rain_node.color.to_rgba32(),
					"ground": float(node.get_meta("c3d_ground", 0.0)),
					"casters": [],
				}
				for cpath in node.get_meta("c3d_casters", []):
					var cnode := node.get_node_or_null(NodePath(cpath))
					if cnode:
						atm.casters.append(str(scene.get_path_to(cnode)))
				for key in ["clock", "rain", "strike", "warning", "target"]:
					atm[key] = str(fields.get(key, ""))
				item.visible = node.visible
				item.canvas_layer = node.layer
				item.c3d_atmosphere = atm
				return item
		if not node.transform.is_equal_approx(Transform2D.IDENTITY) or node.follow_viewport_enabled:
			errors.append(item.path + ": CanvasLayer requer transformação identidade e câmera independente")
		item.visible = node.visible
		item.canvas_layer = node.layer
	elif item.type == "AnimationTree" and OS.get_cmdline_user_args().has("--native-app"):
		pass
	elif item.type not in ["Skeleton2D","Bone2D","PhysicalBone2D","Area2D","RigidBody2D","CharacterBody2D","StaticBody2D","AnimatableBody2D",
			"RayCast2D","ShapeCast2D","PinJoint2D","GrooveJoint2D","DampedSpringJoint2D","CollisionShape2D","CollisionPolygon2D","Camera2D","TileMapLayer",
			"Node","Node2D","Sprite2D","Timer","AnimationPlayer","SubViewport",
			"Control","ScrollContainer","TextureProgressBar","AudioStreamPlayer","WorldEnvironment","GridContainer","PanelContainer","Panel","ProgressBar","HBoxContainer","VBoxContainer","CenterContainer",
			"MarginContainer","SubViewportContainer","TextureRect","Button","Label","ColorRect","HSlider","TextureButton",
			"CheckBox","CheckButton","HSeparator","VSeparator","NinePatchRect"]:
		errors.append(item.path + ": nó 2D sem suporte " + item.type)
	if node is WorldEnvironment and spatial:
		var previous_env: Dictionary = spatial.renderer.surroundings
		if OS.get_cmdline_user_args().has("--native-app") and not previous_env.is_empty() and not nodes.any(func(pair): return pair[0] != node and pair[0] is WorldEnvironment):
			spatial.renderer.surroundings = {}
		else:
			previous_env = {}
		spatial.renderer._visit(node,Transform3D.IDENTITY,item.path)
		var env: Environment = node.environment
		var settings: Dictionary = spatial.renderer.surroundings
		if env and env.background_mode == Environment.BG_SKY and env.sky and env.sky.sky_material is ProceduralSkyMaterial and OS.get_cmdline_user_args().has("--native-app"):
			item.sky_material = _sky_material(env.sky.sky_material)
			item.sky_energy = env.background_energy_multiplier
			item.fog_color = env.fog_light_color.to_abgr32()
			item.fog_density = env.fog_density if env.fog_enabled else 0.0
		if env and env.tonemap_mode in [Environment.TONE_MAPPER_FILMIC, Environment.TONE_MAPPER_REINHARDT]:
			settings.tonemap = "filmic" if env.tonemap_mode == Environment.TONE_MAPPER_FILMIC else "reinhard"
			settings.white = env.tonemap_white
			if env.ambient_light_source == Environment.AMBIENT_SOURCE_BG and env.background_mode in [Environment.BG_CLEAR_COLOR, Environment.BG_COLOR]:
				var bg: Color = RenderingServer.get_default_clear_color() if env.background_mode == Environment.BG_CLEAR_COLOR else env.background_color
				settings.ambient_bg = (bg * env.background_energy_multiplier).clamp().to_rgba32() >> 8
		if node.camera_attributes:
			settings.exposure = node.camera_attributes.exposure_multiplier
		if not previous_env.is_empty():
			var current := settings.duplicate()
			current.erase("path")
			spatial.renderer.surroundings = previous_env
			previous_env = previous_env.duplicate()
			previous_env.erase("path")
			if current != previous_env:
				errors.append(item.path + ": ambientes estáticos incompatíveis entre cenas")
	if node is TextureProgressBar:
		item.fill_mode = node.fill_mode
		if node.fill_mode > 3:
			errors.append(item.path + ": barra radial sem suporte")
		if not OS.get_cmdline_user_args().has("--native-app"):
			# Com nine_patch_stretch as tres camadas sao esticadas em nove fatias
			# no tamanho do controle; o build2d.py compoe cada uma no atlas.
			if node.nine_patch_stretch:
				item.progress_margins = [node.stretch_margin_left, node.stretch_margin_top,
					node.stretch_margin_right, node.stretch_margin_bottom]
			item.progress_layers = []
			for layer in ["under", "progress", "over"]:
				item.progress_layers.append(_image(node.get("texture_" + layer)))
			item.progress_tints = [node.tint_under.to_html(), node.tint_progress.to_html(), node.tint_over.to_html()]
	if node is CanvasItem:
		item.visible = node.visible
		# Save authored poses before the layout viewport can advance physics.
		if node is Node2D:
			item.position = _v(node.position)
		if node is Node2D and (node.rotation != 0 or node is RigidBody2D):
			item.rotation = node.rotation
		if node is TouchScreenButton:
			pass # The renderer scales both textures using the exported hit area.
		elif node is Sprite2D and node.scale.x > 0 and node.scale.y > 0:
			if node.scale != Vector2.ONE:
				item.sprite_scale = _v(node.scale)
		elif node is Label and node.scale.is_equal_approx(Vector2.ONE) and OS.get_cmdline_user_args().has("--native-app"):
			if node.rotation:
				item.rotation = node.rotation
				data.label_rotation = true
			if "pivot_offset_ratio" in node and node.pivot_offset_ratio != Vector2.ZERO:
				item.pivot_offset_ratio = _v(node.pivot_offset_ratio)
		elif not node.get_transform().get_scale().is_equal_approx(Vector2.ONE) or (node is Control and node.rotation != 0):
			errors.append(item.path + ": transformação 2D sem suporte")
		if OS.get_cmdline_user_args().has("--native-app"):
			if node.z_index or not node.z_as_relative:
				item.canvas_z = node.z_index
				item.z_relative = node.z_as_relative
			if node.modulate != Color.WHITE:
				item.modulate = node.modulate.to_abgr32()
				data.modulation = true
			if node.self_modulate != Color.WHITE:
				item.self_modulate = node.self_modulate.to_abgr32()
				data.modulation = true
		elif node.modulate != Color.WHITE:
			item.tint = [node.modulate.r, node.modulate.g, node.modulate.b, node.modulate.a]
	if node is CollisionPolygon2D or node is CollisionShape2D or node is CollisionObject2D or node is TileMapLayer or node is Joint2D or node is RayCast2D or node is ShapeCast2D:
		_collision(node, item)
	if node is Camera2D:
		if node.zoom != Vector2.ONE or node.position_smoothing_enabled or not node.ignore_rotation:
			errors.append(item.path + ": use câmera 2D sem zoom, suavização ou rotação")
		if node.drag_horizontal_enabled or node.drag_vertical_enabled:
			errors.append(item.path + ": use câmera 2D sem arrasto automático (drag_horizontal_enabled, drag_vertical_enabled)")
		item.enabled = node.enabled
		item.camera_offset = _v(node.offset)
		item.center = node.anchor_mode == Camera2D.ANCHOR_MODE_DRAG_CENTER
		if not node.position_smoothing_enabled:
			# Limites só quando saem do padrão do Godot; desligados, a câmera não é limitada.
			if not node.limit_enabled:
				item.limit_enabled = false
			if node.limit_left != -10000000:
				item.limit_left = node.limit_left
			if node.limit_top != -10000000:
				item.limit_top = node.limit_top
			if node.limit_right != 10000000:
				item.limit_right = node.limit_right
			if node.limit_bottom != 10000000:
				item.limit_bottom = node.limit_bottom
	if node is Timer:
		item.wait_time = node.wait_time
		item.time_left = 0
		item.physics = node.process_callback == Timer.TIMER_PROCESS_PHYSICS
		item.one_shot = node.one_shot
		item.autostart = node.autostart
		item.paused = node.paused
		node.autostart = false
	if node is AnimationTree and OS.get_cmdline_user_args().has("--native-app"):
		var compiler = preload("dynamics/rig.gd").new()
		if spatial:
			compiler.compile(node,spatial.renderer,item)
			for issue in compiler.errors:
				errors.append(item.path + ": " + issue)
		else:
			errors.append(item.path + ": AnimationTree requer esqueleto 3D")
	if node is AnimationPlayer:
		var driven := false
		if OS.get_cmdline_user_args().has("--native-app"):
			for tree in scene.find_children("*", "AnimationTree", true, false):
				if tree.get_node_or_null(tree.anim_player) == node:
					driven = true
					break
		var baked := {}
		if not driven and spatial and OS.get_cmdline_user_args().has("--native-app"):
			var compiler = preload("dynamics/rig.gd").new()
			baked = compiler.compile_player(node,spatial.renderer,item)
			for issue in compiler.errors:
				errors.append(item.path + ": " + issue)
		item.clips = {} if driven else _animation(node,baked)
		item.autoplay = node.autoplay
		item.physics = node.callback_mode_process == AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_PHYSICS
		item.animation_root = str(node.root_node)
		item.speed_scale = node.speed_scale
		node.autoplay = ""
	if node is Sprite2D or node is TextureRect:
		item.image = _image(node.texture)
	if node is NinePatchRect:
		data.nine_patch = true
		item.image = _image(node.texture)
		if item.image >= 0:
			item.texture = item.image
		item.region = _v(node.region_rect.position) + _v(node.region_rect.size)
		for prop in ["patch_margin_left", "patch_margin_top", "patch_margin_right", "patch_margin_bottom",
				"axis_stretch_horizontal", "axis_stretch_vertical", "draw_center"]:
			item[prop] = node.get(prop)
	if node is TextureRect or node is TouchScreenButton:
		# Resolve the scene's inherited filter before detaching the node.
		var source: CanvasItem = node
		while source and source.texture_filter == CanvasItem.TEXTURE_FILTER_PARENT_NODE:
			source = null if source.top_level else source.get_parent() as CanvasItem
		var linear := root.canvas_item_default_texture_filter in [
			Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_LINEAR,
			Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_LINEAR_WITH_MIPMAPS]
		if source:
			linear = source.texture_filter in [CanvasItem.TEXTURE_FILTER_LINEAR,
				CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS,
				CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC]
		item.linear_filter = linear
	if node is TextureRect:
		item.stretch_mode = node.stretch_mode
		item.expand_mode = node.expand_mode
		item.flip_h = node.flip_h
		item.flip_v = node.flip_v
	if node is Sprite2D:
		item.centered = node.centered
		# Como no Godot: offset desloca o desenho, a regiao recorta a textura e uma
		# folha de quadros vira uma imagem por quadro. Trocar `frame` em runtime
		# so muda o indice; o script ve a propriedade como qualquer outra.
		if node.offset != Vector2.ZERO:
			item.offset = _v(node.offset)
		if node.texture and node.region_enabled and item.image >= 0:
			var sheet: Image = node.texture.get_image()
			var box: Rect2i = node.region_rect.intersection(Rect2i(Vector2i.ZERO, sheet.get_size()))
			if box.size.x <= 0 or box.size.y <= 0:
				errors.append(item.path + ": região do sprite fora da textura")
			else:
				item.image = _store(sheet.get_region(box))
		elif node.texture and node.hframes * node.vframes != 1:
			if node.frame < 0 or node.frame >= node.hframes * node.vframes:
				errors.append(item.path + ": frame fora da folha de quadros")
			else:
				var sheet: Image = node.texture.get_image()
				if sheet.get_width() % node.hframes or sheet.get_height() % node.vframes:
					errors.append(item.path + ": a textura não divide em %d × %d quadros" % [node.hframes, node.vframes])
				else:
					var w: int = sheet.get_width() / node.hframes
					var h: int = sheet.get_height() / node.vframes
					item.frames = []
					for v in node.vframes:
						for col in node.hframes:
							item.frames.append(_store(sheet.get_region(Rect2i(col * w, v * h, w, h))))
					item.image = item.frames[node.frame]
					item.frame = node.frame
	if node is TextureButton:
		item.texture_normal = _image(node.texture_normal)
		for key in ["texture_pressed","texture_hover","texture_hover_pressed","texture_disabled"]:
			if node.get(key):
				item[key] = _image(node.get(key))
				data.buttonTextures = true
	if node is GridContainer:
		data.grids = true
		item.columns = node.columns
		item.grid_gap = [node.get_theme_constant("h_separation"), node.get_theme_constant("v_separation")]
	if node is HSlider or node is ProgressBar or node is TextureProgressBar:
		item.value = node.value
		item.min_value = node.min_value
		item.max_value = node.max_value
		item.step = node.step
	if node is BaseButton:
		item.disabled = node.disabled
		item.toggle_mode = node.toggle_mode
		item.action_mode = node.action_mode
		item.button_pressed = node.button_pressed
		if node.button_group and OS.get_cmdline_user_args().has("--native-app"):
			var group: ButtonGroup = node.button_group
			if not button_groups.has(group):
				button_groups[group] = button_groups.size() + 1
			item.button_group_id = button_groups[group] * (-1 if group.allow_unpress else 1)
	if node is ColorRect:
		item.color = node.color.to_html()
	if node is Label or node is Button:
		item.text = node.text
		item.uppercase = node is Label and node.uppercase
	if node.get_script() is GDScript and not item.get("addon", false):
		item.script = _script(node.get_script())
		item.props = {}
		for p in node.get_property_list():
			if p.usage & PROPERTY_USAGE_SCRIPT_VARIABLE and p.usage & PROPERTY_USAGE_EDITOR:
				var value = node.get(p.name)
				if typeof(value) in [TYPE_NIL,TYPE_INT,TYPE_FLOAT,TYPE_STRING,TYPE_BOOL]:
					item.props[p.name] = value
				elif value is PackedScene and OS.get_cmdline_user_args().has("--native-app") and value.resource_path.ends_with(".tscn"):
					_queue(value.resource_path)
					item.props[p.name] = {"packed_scene":value.resource_path}
				elif value is Gradient and OS.get_cmdline_user_args().has("--native-app"):
					if value.interpolation_mode not in [Gradient.GRADIENT_INTERPOLATE_LINEAR, Gradient.GRADIENT_INTERPOLATE_CONSTANT] or value.interpolation_color_space != Gradient.GRADIENT_COLOR_SPACE_SRGB:
						errors.append(item.path + ": Gradient requer interpolação linear ou constante em sRGB")
						continue
					var stops := []
					for index in value.get_point_count():
						stops.append([value.get_offset(index), value.get_color(index).to_abgr32()])
					item.props[p.name] = {"gradient": stops, "constant": value.interpolation_mode == Gradient.GRADIENT_INTERPOLATE_CONSTANT}
				elif value is Color and OS.get_cmdline_user_args().has("--native-app"):
					item.props[p.name] = {"abgr": value.to_abgr32()}
				elif value is Node and (scene == value or scene.is_ancestor_of(value)):
					if not item.has("node_refs"):
						item.node_refs = {}
					item.node_refs[p.name] = str(scene.get_path_to(value))
				elif value is Array and value.all(func(x): return typeof(x) in [TYPE_STRING,TYPE_INT,TYPE_FLOAT,TYPE_BOOL]):
					item.props[p.name] = value
				else:
					errors.append(item.path + ": propriedade exportada sem suporte " + p.name)
	for sig in node.get_signal_list():
		for link in node.get_signal_connection_list(sig.name):
			if not link.flags & CONNECT_PERSIST:
				continue
			var cb: Callable = link.callable
			var args := cb.get_bound_arguments()
			for arg in args:
				if typeof(arg) not in [TYPE_NIL, TYPE_INT, TYPE_FLOAT, TYPE_BOOL, TYPE_STRING, TYPE_STRING_NAME]:
					errors.append(item.path + ": argumento de sinal sem suporte " + str(sig.name))
			if sig.name not in ["body_shape_entered", "body_shape_exited", "area_shape_entered", "area_shape_exited",
					"sleeping_state_changed", "area_entered", "area_exited", "body_entered", "body_exited", "timeout", "pressed", "button_down", "button_up", "toggled", "gui_input", "value_changed",
					"animation_finished", "released", "ready", "tree_entered", "tree_exiting", "tree_exited",
					"child_entered_tree", "child_exiting_tree", "child_order_changed"] and not node.has_user_signal(sig.name):
				var script := node.get_script() as GDScript
				if not script or not script.has_script_signal(sig.name):
					errors.append(item.path + ": sinal sem suporte " + str(sig.name))
			if not item.has("links"):
				item.links = []
			var connection := [str(sig.name), str(scene.get_path_to(cb.get_object())), str(cb.get_method())]
			# O Godot também marca conexões instanciadas com bits internos.
			var flags := int(link.flags) & (CONNECT_DEFERRED | CONNECT_ONE_SHOT | CONNECT_REFERENCE_COUNTED | 16)
			if not args.is_empty() or cb.get_unbound_arguments_count() or flags:
				connection.append_array([flags, args, cb.get_unbound_arguments_count()])
			item.links.append(connection)
	for child in node.get_children():
		item.children.append(_read(child, scene, nodes))
	return item


# Resolve inherited themes in Godot while the controls are inside the viewport.
# Only pass font bytes to the build process. The device gets coverage masks.
var ui_fonts := {}


func _flat_style(style: StyleBox) -> Dictionary:
	if style is StyleBoxEmpty:
		return {"bg": "00000000"}
	if not style is StyleBoxFlat:
		return {}
	var flat := style as StyleBoxFlat
	return {
		"bg": flat.bg_color.to_html() if flat.draw_center else "00000000",
		"border": flat.border_color.to_html(),
		"shade": [flat.shadow_size, flat.shadow_offset.x, flat.shadow_offset.y, flat.shadow_color.to_html(), flat.draw_center],
		"aa": flat.anti_aliasing,
		"expand": [flat.expand_margin_left, flat.expand_margin_top, flat.expand_margin_right, flat.expand_margin_bottom],
		"widths": [flat.border_width_left, flat.border_width_top, flat.border_width_right, flat.border_width_bottom],
		"radii": [flat.corner_radius_top_left, flat.corner_radius_top_right, flat.corner_radius_bottom_right, flat.corner_radius_bottom_left],
	}


# Trilho, área preenchida e ícones do Slider, como o Godot resolve. A altura
# útil de cada estilo é a soma das margens de conteúdo.
func _slider_theme(node: HSlider, item: Dictionary) -> void:
	var grabbers := []
	for key in ["grabber", "grabber_highlight", "grabber_disabled"]:
		grabbers.append(_image(node.get_theme_icon(key)))
	var track: StyleBox = node.get_theme_stylebox("slider")
	var area: StyleBox = node.get_theme_stylebox("grabber_area")
	item.slider = {
		"track": _flat_style(track),
		"area": _flat_style(area),
		"area_hi": _flat_style(node.get_theme_stylebox("grabber_area_highlight")),
		"track_size": [track.get_margin(SIDE_LEFT) + track.get_margin(SIDE_RIGHT), track.get_margin(SIDE_TOP) + track.get_margin(SIDE_BOTTOM)],
		"area_size": [area.get_margin(SIDE_LEFT) + area.get_margin(SIDE_RIGHT), area.get_margin(SIDE_TOP) + area.get_margin(SIDE_BOTTOM)],
		"grabber": grabbers,
	}


# O perfil ES5 recebe os estilos que o Godot resolve, inclusive os do tema
# padrão. Sem eles, painéis e botões semitransparentes viram retângulos opacos.
func _control_theme(node: Control, item: Dictionary) -> void:
	if node is PanelContainer or node is Panel:
		item.styles = [_flat_style(node.get_theme_stylebox("panel"))]
	if node is ProgressBar:
		item.styles = [_flat_style(node.get_theme_stylebox("background")), _flat_style(node.get_theme_stylebox("fill"))]
	if node is HSlider:
		_slider_theme(node, item)
	if node is Separator:
		var line := node.get_theme_stylebox("separator") as StyleBoxLine
		if line:
			item.color = line.color.to_html()
			item.thickness = line.thickness
			item.separator_growth = [line.grow_begin, line.grow_end]
	if node is BaseButton:
		var states := ["normal", "pressed", "disabled"]
		var styles := []
		var icons := []
		var inks := []
		for state in states:
			styles.append(_flat_style(node.get_theme_stylebox(state)))
			inks.append(node.get_theme_color("font_color" if state == "normal" else "font_" + state + "_color").to_html())
		for key in ["unchecked", "checked", "unchecked_disabled", "checked_disabled"]:
			icons.append(_image(node.get_theme_icon(key)))
		if node is CheckBox or node is CheckButton:
			# O ícone segue o estado; o fundo do botão fica vazio no tema padrão.
			# Como no Godot, o interruptor do CheckButton fica à direita do texto.
			item.icon_states = icons
			item.icon_gap = node.get_theme_constant("h_separation")
			item.icon_side = 2 if node is CheckButton else 0
		else:
			item.styles = styles
		item.inks = inks


func _native_theme(node: Control, item: Dictionary) -> void:
	if node is ScrollContainer:
		item.scroll_bars = []
		for bar: ScrollBar in [node.get_h_scroll_bar(), node.get_v_scroll_bar()]:
			var extent := bar.get_combined_minimum_size()
			item.scroll_bars.append({
				"thickness": ceili(extent.y if bar is HScrollBar else extent.x),
				"track": _flat_style(bar.get_theme_stylebox("scroll")),
				"grip": _flat_style(bar.get_theme_stylebox("grabber")),
				"down": _flat_style(bar.get_theme_stylebox("grabber_pressed")),
			})
	if node is Label:
		item.autowrap_mode = node.autowrap_mode
		item.wrap_trim = node.autowrap_trim_flags
		item.line_height = node.get_line_height()
		item.line_gap = node.label_settings.line_spacing if node.label_settings else node.get_theme_constant("line_spacing")
	if node is HSlider:
		_slider_theme(node, item)
	if node is TextureProgressBar:
		if node.exp_edit or node.page != 0 or node.rounded or node.allow_greater or node.allow_lesser:
			errors.append(item.path + ": use TextureProgressBar linear, sem página e com valores limitados")
		if node.nine_patch_stretch:
			item.progress_margins = [node.stretch_margin_left, node.stretch_margin_top,
				node.stretch_margin_right, node.stretch_margin_bottom]
		item.progress_layers = []
		for layer in ["under", "progress", "over"]:
			var tex := node.get("texture_" + layer) as Texture2D
			if not tex:
				item.progress_layers.append(null)
				continue
			var img := tex.get_image()
			if not img or img.is_empty():
				errors.append(item.path + ": textura ilegível em texture_" + layer)
				continue
			var tint: Color = node.get("tint_" + layer)
			item.progress_layers.append({
				"png": Marshalls.raw_to_base64(img.save_png_to_buffer()),
				"tint": tint.to_html(),
				# Godot offsets all three nine-patch draws, but only the fill at natural size.
				"offset": _v(node.texture_progress_offset) if node.nine_patch_stretch or layer == "progress" else [0, 0],
			})
	if node is Separator:
		var line := node.get_theme_stylebox("separator") as StyleBoxLine
		if not line:
			errors.append(item.path + ": use StyleBoxLine no separador")
		else:
			item.color = line.color.to_html()
			item.thickness = line.thickness
			item.separator_growth = [line.grow_begin, line.grow_end]
	if node is PanelContainer or node is Panel or node is ScrollContainer:
		item.styles = [_flat_style(node.get_theme_stylebox("panel"))]
	if node is ProgressBar:
		if node.indeterminate or node.exp_edit or node.page != 0 or node.rounded or node.allow_greater or node.allow_lesser:
			errors.append(item.path + ": use ProgressBar linear, determinada, sem página e com valores limitados")
		item.fill_mode = node.fill_mode
		item.show_percentage = node.show_percentage
		item.styles = []
		for key in ["background", "fill"]:
			var box := _flat_style(node.get_theme_stylebox(key))
			if box.is_empty():
				errors.append(item.path + ": use StyleBoxFlat ou StyleBoxEmpty em " + key)
			item.styles.append(box)
	if not (node is Label or node is Button or node is ProgressBar):
		return
	var face := node.get_theme_font("font")
	if node is Label and node.label_settings:
		var settings: LabelSettings = node.label_settings
		if settings.font:
			face = settings.font
		item.color = settings.font_color.to_html()
		item.outline = [settings.outline_size, settings.outline_color.to_html()]
		if settings.shadow_color.a > 0:
			item.shadow = [settings.shadow_offset.x, settings.shadow_offset.y, settings.shadow_color.to_html()]
	else:
		item.outline = [node.get_theme_constant("outline_size"), node.get_theme_color("font_outline_color").to_html()]
		if node is Label:
			var shadow := node.get_theme_color("font_shadow_color")
			if shadow.a > 0:
				item.shadow = [
					node.get_theme_constant("shadow_offset_x"),
					node.get_theme_constant("shadow_offset_y"),
					shadow.to_html(),
				]
	item.ink = item.color
	if node is Button:
		item.align = node.alignment
		# O CheckButton troca a caixa por um interruptor à direita; o toggle é o mesmo.
		if node is CheckBox or node is CheckButton:
			if node.icon or node.is_layout_rtl():
				errors.append(item.path + ": CheckBox requer texto à esquerda, sem ícone extra")
			var prefix := "radio_" if node.button_group else ""
			var checks := []
			for key in ["unchecked", "checked", "unchecked_disabled", "checked_disabled"]:
				checks.append(_image(node.get_theme_icon(prefix + key)))
			item.image = checks[0]
			item.texture_pressed = checks[1]
			item.texture_disabled = checks[2]
			item.texture_hover_pressed = checks[3]
		if item.image >= 0 or not data.icons.is_empty():
			var base := node.get_theme_stylebox("normal")
			var margins := []
			for side in [SIDE_LEFT, SIDE_TOP, SIDE_RIGHT, SIDE_BOTTOM]:
				margins.append(base.get_margin(side))
			var colors := []
			for key in ["icon_normal_color", "icon_pressed_color", "icon_disabled_color"]:
				var color := node.get_theme_color(key)
				colors.append(color.to_abgr32())
				if color != Color.WHITE:
					data.modulation = true
			item.button_icon = {
				"margins": margins, "colors": colors,
				"x": (2 if node is CheckButton else 0) if node is CheckBox or node is CheckButton else node.icon_alignment,
				"y": node.vertical_icon_alignment,
				"gap": node.get_theme_constant("h_separation"),
				"max_width": node.get_theme_constant("icon_max_width"),
				"expand": node.expand_icon,
			}
		item.styles = []
		item.inks = []
		for state in ["normal","pressed","disabled"]:
			item.styles.append(_flat_style(node.get_theme_stylebox(state)))
			var key = "font_color" if state == "normal" else "font_" + state + "_color"
			item.inks.append(node.get_theme_color(key).to_html())
	_native_font(face, item)


func _native_font(face: Font, item: Dictionary) -> void:
	if face is FontVariation:
		if face.spacing_glyph or face.spacing_space:
			item.font_spacing = [face.spacing_glyph, face.spacing_space]
		face = face.base_font if face.base_font else ThemeDB.fallback_font
	if face is FontFile and not item.get("font",{}) and not face.data.is_empty():
		if not ui_fonts.has(face):
			if not data.has("ui_fonts"):
				data.ui_fonts = []
			ui_fonts[face] = data.ui_fonts.size()
			data.ui_fonts.append(Marshalls.raw_to_base64(face.data))
		item.ui_font = ui_fonts[face]


func _layout(node: Node, item: Dictionary) -> void:
	if node is Control:
		item.position = [roundi(node.position.x), roundi(node.position.y)]
		item.size = [roundi(node.size.x), roundi(node.size.y)]
		item.theme_type_variation = str(node.theme_type_variation)
		item.custom_minimum_size = _v(node.custom_minimum_size)
		item.minimum = _v(node.get_minimum_size())
		item.size_flags_horizontal = node.size_flags_horizontal
		item.size_flags_vertical = node.size_flags_vertical
		if OS.get_cmdline_user_args().has("--native-app"):
			if node.pivot_offset != Vector2.ZERO:
				item.pivot_offset = _v(node.pivot_offset)
			item.size_flags_stretch_ratio = node.size_flags_stretch_ratio
			item.clip_contents = node.clip_contents
			if node is ScrollContainer:
				item.scroll_vertical = node.scroll_vertical
				item.scroll_horizontal = node.scroll_horizontal
				item.scroll_axes = [node.horizontal_scroll_mode, node.vertical_scroll_mode]
			if node is BoxContainer:
				item.box_align = node.alignment
				item.gap = node.get_theme_constant("separation")
			if node is MarginContainer:
				item.insets = []
				for side in ["left","top","right","bottom"]:
					item.insets.append(node.get_theme_constant("margin_" + side))
			if node is PanelContainer or node is ScrollContainer:
				var panel: StyleBox = node.get_theme_stylebox("panel")
				item.insets = []
				for side in [SIDE_LEFT,SIDE_TOP,SIDE_RIGHT,SIDE_BOTTOM]:
					item.insets.append(ceili(panel.get_margin(side)))
	if node is ProgressBar:
		# Fundo e preenchimento do tema; a porcentagem usa a fonte e a cor do rotulo.
		item.show_percentage = node.show_percentage
		for pair in [["background", "bg"], ["fill", "fill"]]:
			var box := node.get_theme_stylebox(pair[0]) as StyleBoxFlat
			if box:
				item[pair[1]] = box.bg_color.to_html()
	if node is Label or node is Button or node is ProgressBar:
		item.font_size = node.get_theme_font_size("font_size")
		if node is Label and node.label_settings:
			item.font_size = node.label_settings.font_size
		item.color = node.get_theme_color("font_color").to_html()
		item.align = node.horizontal_alignment if node is Label else 1
		item.valign = node.vertical_alignment if node is Label else 1
	if node is Label:
		item.font = _font(node)
		item.growLeft = node.grow_horizontal == Control.GROW_DIRECTION_BEGIN
		item.expandLeft = node.size_flags_horizontal == (Control.SIZE_EXPAND | Control.SIZE_SHRINK_END)
	if node is Button:
		item.image = _image(node.icon if node.icon else node.get_theme_icon("icon") if node.has_theme_icon("icon") else null)
		var normal := node.get_theme_stylebox("normal") as StyleBoxFlat
		if normal:
			item.bg = normal.bg_color.to_html()
		var theme := ProjectSettings.get_setting("gui/theme/custom","") as String
		if theme:
			var resource := load(theme) as Theme
			for kind in resource.get_icon_type_list():
				if resource.has_icon("icon", kind):
					data.icons[kind] = _image(resource.get_icon("icon",kind))
	if node is PanelContainer or node is Panel:
		var style := node.get_theme_stylebox("panel") as StyleBoxFlat
		if style:
			item.border = style.border_color.to_html()
			item.thickness = style.get_border_width(SIDE_LEFT)
			item.color = style.bg_color.to_html()


	if node is Control:
		if OS.get_cmdline_user_args().has("--native-app"):
			if node.focus_mode != Control.FOCUS_NONE:
				item.focusable = true
			_native_theme(node, item)
		else:
			_control_theme(node, item)


# O próprio projeto resolve ações padrão e personalizadas. Traduzir apenas
# os eventos do barramento CelerOS, sem codificar as ações de um jogo.
func _input_map() -> void:
	var sources := "\n".join(data.scripts.values())
	var uses := RegEx.create_from_string("\\b(?:Input|InputMap)\\s*\\.|func\\s+_(?:unhandled_)?input\\s*\\(")
	if not uses.search(sources):
		return
	data.actions = {}
	data.emulate_mouse = ProjectSettings.get_setting("input_devices/pointing/emulate_mouse_from_touch", true)
	var keys := {40: KEY_ENTER, 41: KEY_ESCAPE, 42: KEY_BACKSPACE, 43: KEY_TAB, 44: KEY_SPACE,
		45: KEY_MINUS, 46: KEY_EQUAL, 47: KEY_BRACKETLEFT, 48: KEY_BRACKETRIGHT, 49: KEY_BACKSLASH,
		51: KEY_SEMICOLON, 52: KEY_APOSTROPHE, 53: KEY_QUOTELEFT, 54: KEY_COMMA, 55: KEY_PERIOD,
		56: KEY_SLASH, 73: KEY_INSERT, 74: KEY_HOME, 75: KEY_PAGEUP, 76: KEY_DELETE, 77: KEY_END,
		78: KEY_PAGEDOWN, 79: KEY_RIGHT, 80: KEY_LEFT, 81: KEY_DOWN, 82: KEY_UP, 88: KEY_KP_ENTER}
	for i in 26:
		keys[4 + i] = KEY_A + i
	for i in 10:
		keys[30 + i] = KEY_0 + ((i + 1) % 10)
	for i in 12:
		keys[58 + i] = KEY_F1 + i
	data.keys = keys
	data.input_constants = {
		"KEY_ESCAPE": KEY_ESCAPE, "KEY_ENTER": KEY_ENTER, "KEY_SPACE": KEY_SPACE,
		"KEY_UP": KEY_UP, "KEY_DOWN": KEY_DOWN, "KEY_LEFT": KEY_LEFT, "KEY_RIGHT": KEY_RIGHT,
		"KEY_TAB": KEY_TAB, "KEY_BACKSPACE": KEY_BACKSPACE, "KEY_DELETE": KEY_DELETE,
		"JOY_BUTTON_A": JOY_BUTTON_A, "JOY_BUTTON_B": JOY_BUTTON_B,
		"JOY_BUTTON_X": JOY_BUTTON_X, "JOY_BUTTON_Y": JOY_BUTTON_Y,
		"JOY_BUTTON_START": JOY_BUTTON_START, "JOY_BUTTON_BACK": JOY_BUTTON_BACK,
		"JOY_BUTTON_DPAD_LEFT": JOY_BUTTON_DPAD_LEFT, "JOY_BUTTON_DPAD_RIGHT": JOY_BUTTON_DPAD_RIGHT,
		"JOY_BUTTON_DPAD_UP": JOY_BUTTON_DPAD_UP, "JOY_BUTTON_DPAD_DOWN": JOY_BUTTON_DPAD_DOWN,
		"JOY_AXIS_LEFT_X": JOY_AXIS_LEFT_X, "JOY_AXIS_LEFT_Y": JOY_AXIS_LEFT_Y,
		"JOY_AXIS_RIGHT_X": JOY_AXIS_RIGHT_X, "JOY_AXIS_RIGHT_Y": JOY_AXIS_RIGHT_Y,
	}
	for i in 26:
		data.input_constants["KEY_" + String.chr(KEY_A + i)] = KEY_A + i
	for i in 10:
		data.input_constants["KEY_" + str(i)] = KEY_0 + i
	for i in 12:
		data.input_constants["KEY_F" + str(i+1)] = KEY_F1 + i
	var bus := RegEx.create_from_string("Input\\s*\\.\\s*(?:is_(?:physical_)?key_pressed|is_joy_button_pressed|get_joy_axis)|InputEvent(?:Key|Joypad)")
	data.bus = bus.search(sources) != null
	for action in InputMap.get_actions():
		if str(action).begins_with("ui_") and not sources.contains(str(action)):
			continue
		var events := []
		for event in InputMap.action_get_events(action):
			if event is InputEventKey:
				var modifiers := (1 if event.ctrl_pressed else 0) | (2 if event.shift_pressed else 0)
				modifiers |= (4 if event.alt_pressed else 0) | (8 if event.meta_pressed else 0)
				events.append(["key", event.physical_keycode if event.physical_keycode else event.keycode, modifiers])
			elif event is InputEventMouseButton:
				events.append(["mouse", event.button_index])
			elif event is InputEventJoypadButton and event.device <= 0:
				events.append(["pad", event.button_index])
			elif event is InputEventJoypadMotion and event.device <= 0:
				events.append(["axis", event.axis, signf(event.axis_value)])
		for binding in events:
			if binding[0] != "mouse":
				data.bus = true
		data.actions[action] = [InputMap.action_get_deadzone(action), events]


func _extract() -> void:
	var args := OS.get_cmdline_user_args()
	data.main = args[0]
	data.clock = {"ticks": ProjectSettings.get_setting("physics/common/physics_ticks_per_second"),
		"steps": ProjectSettings.get_setting("physics/common/max_physics_steps_per_frame")}
	data.name = ProjectSettings.get_setting("application/config/name","Game")
	data.background = ProjectSettings.get_setting("rendering/environment/defaults/default_clear_color", Color.BLACK).to_html()
	viewport = SubViewport.new()
	viewport.size = Vector2i(ProjectSettings.get_setting("display/window/size/viewport_width"),
			ProjectSettings.get_setting("display/window/size/viewport_height"))
	data.size = [viewport.size.x, viewport.size.y]
	root.add_child(viewport)
	_queue(data.main)
	for prop in ProjectSettings.get_property_list():
		var key := str(prop.name)
		if key.begins_with("autoload/"):
			var path := str(ProjectSettings.get_setting(key))
			var script := load(path.trim_prefix("*")) as GDScript
			if not script or not path.begins_with("*"):
				errors.append("Autoload sem suporte: " + key)
				continue
			data.globals[key.trim_prefix("autoload/")] = _script(script)
	var i := 0
	while i < paths.size():
		var path := paths[i]
		i += 1
		var resource := load(path)
		if resource is AudioStream and templates.has(path) and args.has("--native-app"):
			_sound(resource)
			continue
		if resource is ProceduralSkyMaterial and templates.has(path) and args.has("--native-app"):
			_sky_material(resource)
			continue
		var packed := resource as PackedScene
		if not packed:
			if resource and templates.has(path):
				errors.append("preload de %s sem suporte: %s" % [resource.get_class(), path])
			else:
				errors.append("A cena não abriu: " + path)
			continue
		var scene := packed.instantiate()
		if not scene:
			errors.append("Falha ao instanciar " + path)
			continue
		var previous := errors.size()
		var nodes := []
		data.scenes[path] = _read(scene, scene, nodes)
		if templates.has(path) and scene is RigidBody3D and path != data.aliases.get(data.main, data.main):
			# O runtime JS pode instanciar corpos físicos sem reservar malhas no renderizador.
			if OS.get_cmdline_user_args().has("--native-app") or scene.get_children().all(func(n): return n is CollisionShape3D and n.get_child_count() == 0):
				data.scenes[path].rigid_template = true
		if errors.size() > previous:
			# Os scripts já foram coletados. Não montar layouts incompatíveis.
			for n in range(previous, errors.size()):
				errors[n] = path + " " + errors[n]
			scene.free()
			continue
		if "make_convex_from_siblings" in "\n".join(data.scripts.values()):
			for pair in nodes:
				if not pair[0] is CollisionShape3D:
					continue
				var vertices := []
				for sibling in pair[0].get_parent().get_children():
					if sibling is MeshInstance3D and sibling.mesh:
						var t: Transform3D = pair[0].transform.affine_inverse() * sibling.transform
						for surface in sibling.mesh.get_surface_count():
							for point in sibling.mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]:
								vertices.append(spatial.vec(t * point))
				if vertices.size() > 4096:
					errors.append(pair[1].path + ": casco de irmãos acima de 4096 pontos")
				pair[1].convex_siblings = vertices
		for pair in nodes:
			pair[0].set_script(null)
			if pair[0] is RigidBody3D:
				pair[0].freeze = true
		viewport.add_child(scene)
		for frame in 3:
			await process_frame
		for pair in nodes:
			if pair[0] is CSGShape3D and args.has("--native-app"):
				spatial.bake_csg(pair[0], pair[1])
			_layout(pair[0], pair[1])
		# Um painel oculto não recebe layout até ficar visível. Medir também esse estado.
		# A visible child of a hidden panel has not been laid out either.
		# Snapshot the entire hidden subtree before showing its ancestors.
		var hidden := nodes.filter(func(pair): return pair[0] is Control and not pair[0].is_visible_in_tree())
		for pair in hidden:
			pair[0].show()
		for frame in 2:
			await process_frame
		for pair in hidden:
			_layout(pair[0], pair[1])
		scene.free()
	# Instâncias criadas por script usam as medidas e o tema deste projeto.
	var types := "Control|GridContainer|Label|Button|TextureButton|HSlider|ColorRect"
	if OS.get_cmdline_user_args().has("--native-app"):
		types += "|Panel|PanelContainer|MarginContainer|HBoxContainer|VBoxContainer|CenterContainer|ScrollContainer|TextureRect|ProgressBar|NinePatchRect"
	var constructors := RegEx.create_from_string("\\b(" + types + ")\\.new\\s*\\(")
	for match_ in constructors.search_all("\n".join(data.scripts.values())):
		var kind := match_.get_string(1)
		if not data.has("constructors"):
			data.constructors = {}
		if data.constructors.has(kind):
			continue
		var instance := ClassDB.instantiate(kind) as Control
		instance.name = kind
		viewport.add_child(instance)
		var item := _read(instance, instance, [])
		_layout(instance, item)
		data.constructors[kind] = item
		instance.free()
	var source := "\n".join(data.scripts.values())
	if "get_world_2d" in source or "PhysicsServer2D" in source or "Shape2D.new(" in source or (data.get("uses_2d",false) and (
			"one_way_collision" in source or "sync_to_physics" in source or "wall_min_slide_angle" in source or
			"platform_wall_layers" in source or "floor_block_on_wall" in source or "floor_constant_speed" in source or
			"slide_on_ceiling" in source or "audio_bus" in source or "get_shape(" in source or ".collide(" in source or
			"body_shape_" in source or "area_shape_" in source or "collision_exception" in source or "get_rid(" in source or
			"shape_owner" in source or "PhysicsMaterial" in source or "test_move(" in source or "get_collider_rid(" in source or "get_collider_id(" in source)):
		_settings()
		data.uses_2d = true
		data.box2d = true
	# Also resolve script classes constructed without a PackedScene.
	var classes := {}
	for entry in ProjectSettings.get_global_class_list():
		if entry.language == "GDScript":
			classes[entry["class"]] = entry.path
	var used := {}
	var constructors_gd := RegEx.create_from_string("\\b([A-Za-z_]\\w*)\\.new\\s*\\(")
	var checked := 0
	while checked < data.scripts.size():
		var script_path: String = data.scripts.keys()[checked]
		checked += 1
		for found in constructors_gd.search_all(data.scripts[script_path]):
			var class_id := found.get_string(1)
			if classes.has(class_id) and not used.has(class_id):
				var resource := load(classes[class_id]) as GDScript
				used[class_id] = {"type": resource.get_instance_base_type(), "script": _script(resource)}
	if used:
		data.script_classes = used
	if "Engine.get_license_text()" in source:
		data.engine_license = Engine.get_license_text()
	if "PhysicsServer" in source:
		data.damping2 = [ProjectSettings.get_setting("physics/2d/default_linear_damp"), ProjectSettings.get_setting("physics/2d/default_angular_damp")]
		data.damping3 = [ProjectSettings.get_setting("physics/3d/default_linear_damp"), ProjectSettings.get_setting("physics/3d/default_angular_damp")]
		var g3: Vector3 = ProjectSettings.get_setting("physics/3d/default_gravity_vector")
		g3 *= float(ProjectSettings.get_setting("physics/3d/default_gravity"))
		data.gravity3 = [g3.x,g3.y,g3.z]
	if spatial:
		data.renderer = spatial.result()
		errors.append_array(spatial.errors)
		data.bullet = true
		var levels: Array = data.scenes.values().filter(func(s): return not s.get("rigid_template",false) and (s.get("spatial",false) or _contains_3d(s)))
		if OS.get_cmdline_user_args().has("--native-app"):
			# Instanced spatial scenes share one renderer and one physics world.
			data.composition = levels.size() > 1 or templates.keys().any(func(path): return data.scenes.has(path) and levels.has(data.scenes[path]))
		elif levels.size() > 1:
			errors.append("A composição com Bullet requer uma única cena 3D")
	if errors:
		# O compilador reúne estes diagnósticos com os de GDScript.
		data.errors = errors
	_input_map()
	var out := FileAccess.open(args[1], FileAccess.WRITE)
	out.store_string(JSON.stringify(data, "", false, true))
	out.close()
	quit()


func _contains_3d(item: Dictionary) -> bool:
	for child in item.children:
		if child.get("spatial",false) or _contains_3d(child):
			return true
	return false
