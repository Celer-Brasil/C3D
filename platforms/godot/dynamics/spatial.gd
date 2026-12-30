extends RefCounted
# Physics scenes reuse the addon's mesh/material conversion and the ES5 tree
# for scripts in both dimensions. Shapes keep Godot's Y-up coordinates.
var renderer
var errors: Array[String] = []
var nodes := {}

func _init() -> void:
	renderer = load("res://addons/c3d/exporter.gd").new()

func vec(v: Vector3) -> Array:
	return [v.x, v.y, v.z]

func world(n: Node3D) -> Transform3D:
	var t := n.transform
	while not n.top_level and n.get_parent() is Node3D:
		n = n.get_parent()
		t = n.transform * t
	return t

func shape(node: CollisionShape3D, path: String, static_grid := false) -> Dictionary:
	var t := node.transform
	var scale := t.basis.get_scale().abs()
	var s := node.shape
	var d := {"p": vec(t.origin), "r": vec(t.basis.orthonormalized().get_euler())}
	if s is SeparationRayShape3D:
		d.separation = true
	elif s is BoxShape3D:
		d.kind = 1
		d.half = vec(s.size * scale * 0.5)
	elif not scale.is_equal_approx(Vector3.ONE):
		errors.append(path + ": defina o tamanho na forma, sem escala")
	elif s is ConvexPolygonShape3D or s is ConcavePolygonShape3D:
		var convex := s is ConvexPolygonShape3D
		var points: PackedVector3Array = s.points if convex else s.get_faces()
		if not convex and not static_grid and node.get_parent().get_class() != "StaticBody3D":
			errors.append(path + ": malha côncava requer StaticBody3D")
		# APP1 submits long static meshes as consecutive batches of triangles.
		var batches := not convex and not static_grid and OS.get_cmdline_user_args().has("--native-app")
		if points.size() < (4 if convex else 3) or (points.size() > 4096 and not batches):
			errors.append(path + ": contagem de vértices inválida ou acima de 4096")
		d.kind = 5 if convex else 6
		if not convex:
			d.backface_collision = s.backface_collision
		d.half = [1,1,1]
		d.vertices = []
		for p in points:
			d.vertices.append(vec(p))
	elif s is HeightMapShape3D:
		var w: int = s.map_width
		var h: int = s.map_depth
		if node.get_parent().get_class() != "StaticBody3D" or (w-1)*(h-1)*6 > 4096:
			errors.append(path + ": use HeightMapShape3D em StaticBody3D com até 682 células")
			return d
		d.heightmap = true
		var heights: PackedFloat32Array = s.map_data
		d.kind = 6
		d.half = [1,1,1]
		d.vertices = []
		for z in range(h-1):
			for x in range(w-1):
				var first := z*w+x
				for tri in [[first,first+w,first+1],[first+1,first+w,first+w+1]]:
					if not is_finite(heights[tri[0]]) or not is_finite(heights[tri[1]]) or not is_finite(heights[tri[2]]):
						continue
					for i in tri:
						d.vertices.append([i%w-(w-1)*0.5,heights[i],floori(float(i)/w)-(h-1)*0.5])
		if d.vertices.is_empty():
			errors.append(path + ": mapa de altura vazio")
	elif s is WorldBoundaryShape3D:
		if node.get_parent().get_class() != "StaticBody3D":
			errors.append(path + ": plano de limite requer StaticBody3D")
		d.kind = 7
		d.half = [1,1,1]
		d.plane = vec(s.plane.normal) + [s.plane.d]
	elif s is SphereShape3D:
		d.kind = 2
		d.half = [s.radius, 0, 0]
	elif s is CapsuleShape3D:
		d.kind = 3
		d.half = [s.radius, s.height - 2 * s.radius, 0]
	elif s is CylinderShape3D:
		d.kind = 4
		d.half = [s.radius, s.height / 2, s.radius]
	else:
		errors.append(path + ": forma 3D sem suporte no Bullet")
	return d

func joint(n: Joint3D, d: Dictionary) -> void:
	d.a = str(n.node_a)
	d.b = str(n.node_b)
	d.collide = not n.exclude_nodes_from_collision
	d.priority = n.solver_priority
	if (not n.node_a.is_empty() and not n.get_node_or_null(n.node_a)) or (not n.node_b.is_empty() and not n.get_node_or_null(n.node_b)):
		errors.append(d.path + ": corpo da junta não encontrado")
	d.params = []
	if n is Generic6DOFJoint3D:
		d.flags = []
		for axis in ["x","y","z"]:
			var values := []
			var flags := []
			for i in Generic6DOFJoint3D.PARAM_MAX:
				values.append(n.call("get_param_"+axis,i))
			for i in Generic6DOFJoint3D.FLAG_MAX:
				flags.append(n.call("get_flag_"+axis,i))
			d.params.append(values)
			d.flags.append(flags)
		if n.has_target_rotation():
			var q: Quaternion = n.get_angular_target_rotation()
			d.target = [q.x,q.y,q.z,q.w]
	else:
		var count := int(ClassDB.class_get_integer_constant(n.get_class(),"PARAM_MAX")) if not n is PinJoint3D else 3
		for i in count:
			d.params.append(n.call("get_param",i))
	if n is HingeJoint3D:
		d.kind = 1
		d.flags = [n.get_flag(0),n.get_flag(1)]
		d.limit = n.get("angular_limit/enable")
		d.low = n.get("angular_limit/lower")
		d.high = n.get("angular_limit/upper")
		d.limit_bias = n.get("angular_limit/bias")
		d.softness = n.get("angular_limit/softness")
		d.relaxation = n.get("angular_limit/relaxation")
		d.motor = n.get("motor/enable")
		d.speed = n.get("motor/target_velocity")
		d.impulse = n.get("motor/max_impulse")
	elif n is PinJoint3D:
		d.kind = 2
	elif n is SliderJoint3D:
		d.kind = 3
		d.low = n.get("linear_limit/lower_distance")
		d.high = n.get("linear_limit/upper_distance")
		d.angular_low = n.get("angular_limit/lower_angle")
		d.angular_high = n.get("angular_limit/upper_angle")
	elif n is ConeTwistJoint3D:
		d.kind = 4
		d.low = n.get("swing_span")
		d.high = n.get("twist_span")
	elif n is Generic6DOFJoint3D:
		d.kind = 5
		d.axes = []
		for prefix in ["linear","angular"]:
			for axis in ["x","y","z"]:
				var k: String = prefix + "_limit_" + axis + "/"
				var spring: String = prefix + "_spring_" + axis + "/"
				for key in [k+"enabled", k+"lower_"+("distance" if prefix == "linear" else "angle"),
						k+"upper_"+("distance" if prefix == "linear" else "angle"), spring+"enabled",
						spring+"stiffness",spring+"damping",spring+"equilibrium_point"]:
					var value = n.get(key)
					if value == null:
						errors.append(d.path + ": opção de junta inválida " + key)
					else:
						d.axes.append(float(value))
	else:
		errors.append(d.path + ": junta sem suporte")

func collect(n: Node3D, item: Dictionary) -> void:
	var t := world(n)
	var d := {"p": vec(t.origin), "r": vec(t.basis.orthonormalized().get_euler()), "dim": 3, "path": item.path}
	item.spatial = true
	item.visible = n.visible
	item.position = d.p
	item.rotation = d.r
	if OS.get_cmdline_user_args().has("--native-app") and n.get_class() in ["Node3D","Camera3D","Marker3D","Label3D"]:
		if not n.scale.is_equal_approx(Vector3.ONE) and n.scale.is_equal_approx(Vector3.ONE * n.scale.x):
			item.uniform_scale = n.scale.x
		item.local_position = vec(n.position)
		item.local_rotation = vec(n.rotation)
		item.top_level = n.top_level
	var gravity: Vector3 = ProjectSettings.get_setting("physics/3d/default_gravity_vector")
	d.gravity = vec(gravity * float(ProjectSettings.get_setting("physics/3d/default_gravity")))
	if n is GridMap and OS.get_cmdline_user_args().has("--native-app"):
		grid_map(n,item,t,d)
	elif n is Joint3D:
		joint(n,d)
		item.link3 = d
	elif n is RayCast3D or n is ShapeCast3D:
		var parent := n.get_parent()
		while parent is Node3D and not nodes.has(parent):
			parent = parent.get_parent()
		var attached: bool = not n.top_level and nodes.has(parent)
		var local: Transform3D = world(parent).affine_inverse() * t if attached else t
		item.debug_shape_custom_color = n.debug_shape_custom_color.to_html()
		if n is RayCast3D:
			item.debug_shape_thickness = n.debug_shape_thickness
		item.ray3 = {"parent": str(n.get_path_to(parent)) if attached else ""}
		item.position = vec(local.origin)
		item.rotation = vec(local.basis.orthonormalized().get_euler())
		item.ray_local = {"position":vec(n.position),"rotation":vec(n.rotation)}
		item.target_position = vec(n.target_position)
		for key in ["collision_mask", "enabled", "exclude_parent", "collide_with_bodies", "collide_with_areas"]:
			item[key] = n.get(key)
		if not local.basis.get_scale().is_equal_approx(Vector3.ONE):
			errors.append(item.path + ": consulta 3D requer escala unitária")
		if n is ShapeCast3D:
			item.margin = n.margin
			item.max_results = n.max_results
			if n.shape is BoxShape3D or n.shape is SphereShape3D or n.shape is CapsuleShape3D or n.shape is CylinderShape3D:
				var probe := CollisionShape3D.new()
				probe.shape = n.shape
				item.shape = primitive(n.shape)
				item.cast = shape(probe,item.path)
				probe.free()
			elif n.shape is ConvexPolygonShape3D:
				var hull := n.shape as ConvexPolygonShape3D
				if hull.points.size() < 4 or hull.points.size() > 4096:
					errors.append(item.path + ": ShapeCast3D requer de 4 a 4096 vértices")
				item.shape = {"type":hull.get_class(),"points":[],"margin":hull.margin}
				for point in hull.points:
					item.shape.points.append(vec(point))
				item.cast = {"kind":5}
			else:
				errors.append(item.path + ": ShapeCast3D requer uma forma convexa")
		else:
			item.hit_from_inside = n.hit_from_inside
			item.hit_back_faces = n.hit_back_faces
	elif n is SpringArm3D:
		item.independent = n.top_level
		item.spring_length = n.spring_length
		item.margin = n.margin
		item.collision_mask = n.collision_mask
		item.mount = vec(n.position)
		item.mount_rotation = vec(n.rotation)
		if n.shape:
			item.shape = primitive(n.shape)
			if not item.shape:
				errors.append(item.path + ": SpringArm3D requer uma primitiva convexa")
		item.follow = []
		for c in n.get_children():
			if c is Node3D and not c.top_level:
				item.follow.append([c.get_index(),vec(c.rotation)])
	elif n is VehicleWheel3D:
		if not n.get_parent() is VehicleBody3D:
			errors.append(item.path + ": roda sem VehicleBody3D")
		item.mount = vec(n.position)
		item.mount_rotation = vec(n.rotation)
		item.direction = vec(-n.basis.y.normalized())
		item.axle = vec(-n.basis.x.normalized())
		for key in ["brake","engine_force","steering","wheel_radius","wheel_rest_length",
				"wheel_friction_slip","wheel_roll_influence","suspension_stiffness","suspension_travel",
				"suspension_max_force","damping_compression","damping_relaxation","use_as_traction","use_as_steering"]:
			item[key] = n.get(key)
		item.wheel_meshes = []
		nodes[n] = {"kind":2,"meshes":item.wheel_meshes}
	elif n is Skeleton3D:
		item.bones = []
		for i in n.get_bone_count():
			var pose: Transform3D = t * n.get_bone_global_pose(i)
			item.bones.append({"name":str(n.get_bone_name(i)),"parent":n.get_bone_parent(i),
				"origin":vec(pose.origin),"rotation":vec(pose.basis.get_euler())})
	elif n is PhysicalBoneSimulator3D:
		item.active = n.active
	elif n is SoftBody3D:
		soft_mesh(n,item,t)
	elif n is CollisionObject3D:
		var scale := t.basis.get_scale()
		var bake := 1.0
		if not scale.is_equal_approx(Vector3.ONE):
			# The static renderer already includes ancestor scale. Bake the
			# same similarity transform into local offsets and shape geometry.
			if n.get_class() == "StaticBody3D" and OS.get_cmdline_user_args().has("--native-app") and scale.x > 0 and t.basis.is_equal_approx(t.basis.orthonormalized().scaled(Vector3.ONE * scale.x)):
				bake = scale.x
			else:
				errors.append(item.path + ": use escala unitária no corpo ou uniforme positiva no StaticBody3D")
		item.ray_pickable = n.input_ray_pickable
		item.capture_input_on_drag = n.get_capture_input_on_drag()
		item.disable_mode = n.disable_mode
		item.collision_priority = n.collision_priority
		if n is StaticBody3D:
			item.constant_linear_velocity = vec(n.constant_linear_velocity)
			item.constant_angular_velocity = vec(n.constant_angular_velocity)
		d.layer = n.collision_layer
		d.mask = n.collision_mask
		d.kind = 0
		d.shapes = []
		d.meshes = []
		for child in n.get_children():
			if child is CollisionShape3D and child.shape:
				var desc := shape(child,item.path)
				if bake != 1.0:
					for point in [desc.p] + desc.get("vertices", []):
						for axis in 3:
							point[axis] *= bake
					if desc.has("plane"):
						desc.plane[3] *= bake
					elif not desc.has("vertices") and desc.has("half"):
						for axis in 3:
							desc.half[axis] *= bake
				desc.child = child.get_index()
				desc.index = d.shapes.size()
				desc.disabled = child.disabled
				d.shapes.append(desc)
			if child is CollisionPolygon3D and not child.disabled:
				var polygon: PackedVector2Array = child.polygon
				var indices := Geometry2D.triangulate_polygon(polygon)
				if indices.is_empty() or child.depth <= 0:
					errors.append(item.path + ": polígono ou profundidade inválida")
				for index in range(0,indices.size(),3):
					var points := []
					for j in range(3):
						var p: Vector2 = polygon[indices[index+j]]
						for sign_z in [-0.5,0.5]:
							points.append(vec((child.transform * Vector3(p.x,p.y,child.depth*sign_z)) * bake))
					d.shapes.append({"kind":5,"p":[0,0,0],"half":[1,1,1],"vertices":points})
		# A static joint anchor can exist without collision geometry.
		if d.shapes.is_empty() and not n is StaticBody3D:
			errors.append(item.path + ": faltam formas ativas")
		if n is AnimatableBody3D:
			item.sync_to_physics = n.sync_to_physics
		if n is Area3D:
			for k in ["wind_force_magnitude","wind_attenuation_factor","audio_bus_override","reverb_bus_enabled","reverb_bus_amount","reverb_bus_uniformity"]:
				item[k] = n.get(k)
			item.wind_source_path = str(n.wind_source_path)
			item.audio_bus_name = str(n.audio_bus_name)
			item.reverb_bus_name = str(n.reverb_bus_name)
			d.kind = 3
			item.monitoring = n.monitoring
			item.monitorable = n.monitorable
			item.area_defaults = {
					"priority": n.priority, "modes": [n.gravity_space_override,
						n.linear_damp_space_override, n.angular_damp_space_override],
					"gravity": n.gravity, "point": n.gravity_point,
					"center": vec(n.gravity_point_center), "unit": n.gravity_point_unit_distance,
					"direction": vec(n.gravity_direction),
					"linear": n.linear_damp, "angular": n.angular_damp
				}
			if n.gravity_space_override or n.linear_damp_space_override or n.angular_damp_space_override:
				item.field = item.area_defaults
		if n is CharacterBody3D or n is AnimatableBody3D:
			d.kind = 2
			item.velocity = vec(n.velocity) if n is CharacterBody3D else [0,0,0]
		if n is CharacterBody3D:
			item.up_direction = vec(n.up_direction)
			for key in ["motion_mode", "max_slides", "safe_margin", "floor_max_angle", "floor_snap_length",
					"platform_floor_layers", "platform_on_leave", "floor_stop_on_slope",
					"platform_wall_layers","wall_min_slide_angle","floor_constant_speed","floor_block_on_wall","slide_on_ceiling"]:
				item[key] = n.get(key)
		if n is RigidBody3D or n is StaticBody3D:
			var mat: PhysicsMaterial = n.physics_material_override
			d.friction = mat.friction if mat else 1.0
			d.bounce = mat.bounce if mat else 0.0
			if mat:
				item.physics_material_override = {"friction":mat.friction,"bounce":mat.bounce,"rough":mat.rough,"absorbent":mat.absorbent}
		if n is VehicleBody3D:
			item.brake = n.brake
			item.engine_force = n.engine_force
			item.steering = n.steering
		if n is RigidBody3D or n is PhysicalBone3D:
			if n is PhysicalBone3D:
				physical_bone(n,item,d)
			item.freeze = true if n is PhysicalBone3D else n.freeze
			d.kind = 0 if item.freeze else 1
			d.mass = n.mass
			d.gravity_scale = n.gravity_scale
			for key in ["mass", "can_sleep", "gravity_scale"]:
				item[key] = n.get(key)
			d.linear_damp = n.linear_damp
			d.angular_damp = n.angular_damp
			item.damping = [n.linear_damp, n.angular_damp, n.linear_damp_mode, n.angular_damp_mode]
			if n.linear_damp_mode == 0:
				d.linear_damp += float(ProjectSettings.get_setting("physics/3d/default_linear_damp"))
			if n.angular_damp_mode == 0:
				d.angular_damp += float(ProjectSettings.get_setting("physics/3d/default_angular_damp"))
			item.sleeping = false if n is PhysicalBone3D else n.sleeping
			d.lock_rotation = false if n is PhysicalBone3D else n.lock_rotation
			d.can_sleep = n.can_sleep
			d.ccd = false if n is PhysicalBone3D else n.continuous_cd
			d.velocity = vec(n.linear_velocity)
			d.spin = vec(n.angular_velocity)
			item.linear_velocity = d.velocity
			item.angular_velocity = d.spin
			item.contact_monitor = false if n is PhysicalBone3D else n.contact_monitor
			item.max_contacts_reported = 0 if n is PhysicalBone3D else n.max_contacts_reported
			item.constant_force = [0,0,0] if n is PhysicalBone3D else vec(n.constant_force)
			item.constant_torque = [0,0,0] if n is PhysicalBone3D else vec(n.constant_torque)
			for key in ["center_of_mass_mode", "custom_integrator", "lock_rotation", "continuous_cd", "linear_damp_mode", "angular_damp_mode", "freeze_mode", "axis_lock_linear_x", "axis_lock_linear_y", "axis_lock_linear_z", "axis_lock_angular_x", "axis_lock_angular_y", "axis_lock_angular_z"]:
				if key in n:
					item[key] = n.get(key)
			item.center_of_mass = [0,0,0] if n is PhysicalBone3D else vec(n.center_of_mass)
			item.inertia = [0,0,0] if n is PhysicalBone3D else vec(n.inertia)
			item.default_damping = [ProjectSettings.get_setting("physics/3d/default_linear_damp"), ProjectSettings.get_setting("physics/3d/default_angular_damp")]
		item.collision_layer = d.layer
		item.collision_mask = d.mask
		item.body3 = d
		nodes[n] = d
	elif n is Label3D and OS.get_cmdline_user_args().has("--native-app"):
		if not n.no_depth_test or n.autowrap_mode or not n.scale.is_equal_approx(Vector3.ONE * n.scale.x):
			errors.append(item.path + ": Label3D requer no_depth_test, escala uniforme e texto sem quebra automática")
		if n.billboard not in [BaseMaterial3D.BILLBOARD_DISABLED, BaseMaterial3D.BILLBOARD_ENABLED]:
			errors.append(item.path + ": use billboard desativado ou voltado para a câmera em Label3D")
		var linear: bool = n.texture_filter in [
			BaseMaterial3D.TEXTURE_FILTER_LINEAR,
			BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS,
			BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC,
		]
		item.label3 = [n.pixel_size, n.offset.x, n.offset.y, n.double_sided, n.billboard, n.fixed_size, linear]
	elif n is CPUParticles3D and OS.get_cmdline_user_args().has("--native-app"):
		var trail: bool = not n.one_shot
		if n.amount > 64 or (not trail and n.explosiveness < 0.99):
			errors.append(item.path + ": use rajada única ou rastro de até 64 partículas")
		if trail and (not n.get_parent() is RigidBody3D or n.local_coords or n.top_level or
				n.emission_shape != CPUParticles3D.EMISSION_SHAPE_POINT or n.explosiveness != 0 or
				n.randomness != 0 or n.lifetime_randomness != 0 or n.initial_velocity_max != 0 or
				n.preprocess != 0 or n.speed_scale != 1):
			errors.append(item.path + ": rastro requer corpo rígido, emissão uniforme pontual no espaço global e velocidade inicial zero")
			return
		item.emitting = n.emitting
		var plane := n.mesh as PlaneMesh
		var sphere := n.mesh as SphereMesh
		if (not plane and not sphere) or not n.mesh.material is StandardMaterial3D or n.emission_shape not in [
				CPUParticles3D.EMISSION_SHAPE_POINT, CPUParticles3D.EMISSION_SHAPE_SPHERE,
				CPUParticles3D.EMISSION_SHAPE_SPHERE_SURFACE]:
			errors.append(item.path + ": use PlaneMesh ou SphereMesh com StandardMaterial3D e emissão pontual ou esférica")
			return
		var mat := n.mesh.material as StandardMaterial3D
		var img: Image
		if mat.albedo_texture:
			img = mat.albedo_texture.get_image()
			if img.is_compressed():
				img.decompress()
			img.resize(16,16,Image.INTERPOLATE_BILINEAR)
		var mask := []
		for y in 16:
			for x in 16:
				var texel := img.get_pixel(x,y) if img else Color.WHITE
				var coverage := clampf(8.5 - Vector2(x - 7.5, y - 7.5).length(), 0, 1) if sphere else 1.0
				mask.append(roundi(32 * coverage * texel.a * texel.v))
		var sizes := []
		var colors := []
		for i in 17:
			var factor: float = n.scale_amount_curve.sample(i / 16.0) if n.scale_amount_curve else 1.0
			var width := sphere.radius * 2.0 if sphere else plane.size.x
			sizes.append(width * n.scale_amount_max * factor)
			var tint: Color = mat.albedo_color * n.color
			if n.color_ramp and mat.vertex_color_use_as_albedo:
				tint *= n.color_ramp.sample(i / 16.0)
			colors.append(tint.to_html())
		item.particles = {"amount":n.amount, "duration":n.lifetime, "origin":vec(n.position), "trail":trail,
			"direction":vec(n.direction.normalized()), "spread":deg_to_rad(n.spread),
			"velocity":n.initial_velocity_max, "minimum":n.initial_velocity_min, "gravity":vec(n.gravity),
			"radius":n.emission_sphere_radius if n.emission_shape != CPUParticles3D.EMISSION_SHAPE_POINT else 0.0,
			"volume":n.emission_shape == CPUParticles3D.EMISSION_SHAPE_SPHERE,
			"randomness":n.lifetime_randomness,
			"mask":mask,"sizes":sizes,"colors":colors,
			"additive":mat.blend_mode == BaseMaterial3D.BLEND_MODE_ADD}
	elif n is MeshInstance3D and n.visible and n.mesh:
		var parent := n.get_parent()
		while parent is Node3D and not nodes.has(parent):
			parent = parent.get_parent()
		var dynamic: bool = nodes.has(parent) and (nodes[parent].kind in [1,2] or parent is RigidBody3D)
		var model := t
		if item.get("mesh_motion", false):
			if dynamic or n.skin or n.rotation_order != EULER_ORDER_YXZ:
				errors.append(item.path + ": trilha de malha requer rotação YXZ sem esqueleto ou corpo dinâmico")
				return
			# Bake the mesh scale only. Keep local translation and rotation
			# in the node so its player and parent can move it independently.
			model.basis = Basis.from_scale(n.scale)
			item.local_position = vec(n.position)
			item.local_rotation = vec(n.rotation)
			item.top_level = n.top_level
		elif dynamic:
			model = world(parent).affine_inverse() * t
			item.mesh_pivot = vec(model.origin)
		var slot: int = renderer.objects.size()
		renderer._mesh(n,model,item.path)
		if renderer.objects.size() > slot:
			item.mesh_slot = slot
			if not dynamic and n.mesh.get_surface_count() == 1 and OS.get_cmdline_user_args().has("--native-app"):
				var finish := n.get_active_material(0) as BaseMaterial3D
				if (finish
						and finish.shading_mode == BaseMaterial3D.SHADING_MODE_PER_PIXEL
						and finish.specular_mode == BaseMaterial3D.SPECULAR_SCHLICK_GGX
						and finish.metallic == 0.0
						and not finish.roughness_texture
						and not finish.metallic_texture
						and finish.roughness < 1.0
						and finish.metallic_specular > 0.0):
					renderer.objects[slot].gloss = [finish.metallic_specular, finish.roughness]
		if dynamic and renderer.objects.size() > slot:
			var obj: Dictionary = renderer.objects[slot]
			obj.rigid = true
			obj.cast_shadow = n.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			# The skinned raster has diffuse lighting only. Reserve a small
			# indirect contribution for metal instead of lighting it as paint.
			if renderer.skins.has(n):
				for i in obj.surfaces.size():
					var mat := n.get_active_material(i) as BaseMaterial3D
					var surface: Dictionary = obj.surfaces[i]
					if not mat or mat.metallic_texture or mat.metallic <= 0.0 or surface.glow or surface.has("colors"):
						continue
					var base := Color.hex((surface.color << 8) | 255).srgb_to_linear()
					var indirect := lerpf(1.0, 0.08, mat.metallic)
					surface.color = (base * indirect).linear_to_srgb().to_rgba32() >> 8
			if n.mesh.get_surface_count() == 1:
				var material: Material = n.get_active_material(0)
				if material is BaseMaterial3D and material.clearcoat_enabled:
					obj.coat = [material.clearcoat, material.clearcoat_roughness]
			obj.at = renderer._xyz(t.origin)
			var offset: Array = renderer._xyz(model.origin)
			for surface in obj.surfaces:
				for point in surface.points:
					for i in 3:
						point[i] += offset[i]
			nodes[parent].meshes.append(slot)
	elif n is AudioStreamPlayer3D:
		pass
	elif n is Camera3D and (n.get_script() or n.get_parent() is SpringArm3D) and not n.get_child_count():
		# The tree compiler owns this script, the rasterizer only needs the lens.
		var lens := n.duplicate(0) as Camera3D
		lens.set_script(null)
		renderer._visit(lens, t * n.transform.affine_inverse(), item.path)
		lens.free()
		renderer.cameras.back().script = true
		item.live_camera = true
	elif n is Camera3D or n is Light3D:
		var live: bool = n is Light3D and OS.get_cmdline_user_args().has("--native-app") and OS.get_environment("C3D_APP_LIGHTS") != "0"
		if n.get_child_count() != 0 or (n.get_script() and not live):
			errors.append(item.path + ": a câmera e as luzes devem ser fixas e sem filhos")
		else:
			var previous: int = renderer.lights.size()
			# Keep an initially hidden lamp in the native table. SceneTree
			# visibility, including the ancestors, is evaluated each frame.
			if live and (not n.visible or n.get_script()):
				var copy := n.duplicate(0) as Light3D
				copy.set_script(null)
				copy.visible = true
				renderer._visit(copy, t * n.transform.affine_inverse(), item.path)
				copy.free()
			else:
				renderer._visit(n, t * n.transform.affine_inverse(), item.path)
			if n is Light3D and renderer.lights.size() > previous:
				item.light_slot = previous
				var light: Dictionary = renderer.lights.back()
				light.shadow = n.shadow_enabled
				if n is SpotLight3D:
					light.range = n.spot_range
					light.attenuation = n.spot_attenuation
					light.angle_attenuation = n.spot_angle_attenuation
				elif n is OmniLight3D:
					if n.get_parent() is RigidBody3D and not n.top_level:
						item.body_lamp = true
						item.position = vec(n.position)
					item.omni_range = n.omni_range
					light.range = n.omni_range
					light.attenuation = n.omni_attenuation
	elif n is CollisionShape3D:
		var s = n.shape
		item.position = vec(n.position)
		item.rotation = vec(n.rotation)
		item.shape_scale = vec(n.scale.abs())
		item.disabled = n.disabled
		if s is SeparationRayShape3D:
			item.separation = true
			item.shape = {"type":"SeparationRayShape3D","length":s.length,"slide_on_slope":s.slide_on_slope}
		elif s is BoxShape3D:
			item.shape = {"type":"BoxShape3D", "size":vec(s.size)}
		elif s is SphereShape3D:
			item.shape = {"type":"SphereShape3D", "radius":s.radius}
		elif s is CapsuleShape3D or s is CylinderShape3D:
			item.shape = {"type":s.get_class(), "radius":s.radius, "height":s.height}
		elif s is WorldBoundaryShape3D:
			item.shape = {"type":s.get_class(),"plane":{"normal":vec(s.plane.normal),"d":s.plane.d}}
		elif s is HeightMapShape3D:
			item.shape = {"type":s.get_class(),"map_width":s.map_width,"map_depth":s.map_depth,"map_data":Array(s.map_data)}
		elif s is ConvexPolygonShape3D or s is ConcavePolygonShape3D:
			var points := []
			for point in (s.points if s is ConvexPolygonShape3D else s.get_faces()):
				points.append(vec(point))
			if s is ConvexPolygonShape3D:
				item.shape = {"type":s.get_class(),"points":points,"margin":s.margin}
			else:
				item.shape = {"type":s.get_class(),"faces":points,"backface_collision":s.backface_collision}
		item.debug_color = n.debug_color.to_html()
		item.debug_fill = n.debug_fill
	elif n is CollisionPolygon3D:
		item.position = vec(n.position)
		item.rotation = vec(n.rotation)
		item.disabled = n.disabled
		item.depth = n.depth
		item.polygon = []
		for point in n.polygon:
			item.polygon.append([point.x,point.y])
		item.debug_color = n.debug_color.to_html()
		item.debug_fill = n.debug_fill
	elif n.get_class() == "Node3D" or n is Marker3D:
		pass
	else:
		errors.append(item.path + ": nó 3D sem suporte " + n.get_class())

func result() -> Dictionary:
	errors.append_array(renderer.errors)
	return {"objects":renderer.objects, "lights":renderer.lights, "cameras":renderer.cameras,
		"textures":renderer.textures, "environment":renderer.surroundings}

func primitive(s: Shape3D) -> Dictionary:
	if s is BoxShape3D:
		return {"type":"BoxShape3D", "size":vec(s.size)}
	if s is SphereShape3D:
		return {"type":"SphereShape3D", "radius":s.radius}
	if s is CapsuleShape3D or s is CylinderShape3D:
		return {"type":s.get_class(), "radius":s.radius, "height":s.height}
	return {}

func physical_bone(n: PhysicalBone3D,item: Dictionary,d: Dictionary) -> void:
	var sim := n.get_parent()
	var rig := sim.get_parent() as Skeleton3D
	if not sim is PhysicalBoneSimulator3D or not rig:
		errors.append(item.path + ": PhysicalBone3D requer um simulador sob Skeleton3D")
		return
	item.bone_name = str(n.get("bone_name"))
	item.bone_id = rig.find_bone(item.bone_name)
	item.body_offset = {"origin":vec(n.body_offset.origin),"rotation":vec(n.body_offset.basis.get_euler())}
	item.joint_offset = {"origin":vec(n.joint_offset.origin),"rotation":vec(n.joint_offset.basis.get_euler())}
	item.joint_type = n.joint_type
	item.joint_rotation = vec(n.joint_rotation)
	d.friction = n.friction
	d.bounce = n.bounce
	item.friction = d.friction
	item.bounce = d.bounce
	if item.bone_id < 0:
		errors.append(item.path + ": osso não localizado " + item.bone_name)
		return
	var pose := world(rig) * rig.get_bone_global_pose(item.bone_id) * n.body_offset
	item.position = vec(pose.origin)
	item.rotation = vec(pose.basis.get_euler())
	var frame: Transform3D = pose * n.joint_offset
	item.frame = {"p":vec(frame.origin),"r":vec(frame.basis.get_euler()),"collide":false}
	var keys := ["angular_limit_enabled","angular_limit_lower","angular_limit_upper","swing_span","twist_span","linear_limit_lower","linear_limit_upper"]
	for k in keys:
		var value = n.get("joint_constraints/"+k)
		if value != null:
			item.frame[k] = value

func soft_mesh(n: SoftBody3D, item: Dictionary, t: Transform3D) -> void:
	if not n.mesh or n.mesh.get_surface_count() != 1 or (n.mesh is ArrayMesh and n.mesh.surface_get_primitive_type(0) != Mesh.PRIMITIVE_TRIANGLES):
		errors.append(item.path + ": SoftBody3D requer uma superfície de triângulos")
		return
	var arrays := n.mesh.surface_get_arrays(0)
	var points: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	if points.size() > 2048 or points.size() < 3:
		errors.append(item.path + ": use de 3 a 2048 pontos no corpo deformável")
		return
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX] if arrays[Mesh.ARRAY_INDEX] != null else PackedInt32Array(range(points.size()))
	for key in ["collision_layer","collision_mask","linear_stiffness","simulation_precision","damping_coefficient",
			"drag_coefficient","pressure_coefficient","shrinking_factor","total_mass","disable_mode","ray_pickable"]:
		item[key] = n.get(key)
	item.parent_collision_ignore = str(n.parent_collision_ignore)
	item.pins = Array(n.get("pinned_points"))
	item.point_count = points.size()
	var gravity: Vector3 = ProjectSettings.get_setting("physics/3d/default_gravity_vector")
	item.soft = {"vertices":[],"triangles":Array(indices),"gravity":vec(gravity * float(ProjectSettings.get_setting("physics/3d/default_gravity")))}
	for point in points:
		item.soft.vertices.append(vec(t * point))
	item.mesh_slot = renderer.objects.size()
	renderer._mesh(n,t,item.path)
	if renderer.objects.size() > item.mesh_slot:
		var obj: Dictionary = renderer.objects[item.mesh_slot]
		obj.rigid = true
		obj.deform = true

# Static APP1 grids share material conversion with ordinary 3D models.
# Preserve the authored collider separately from the visual LOD.
func grid_map(grid: GridMap, item: Dictionary, t: Transform3D, d: Dictionary) -> void:
	var lib := grid.mesh_library
	if not lib or not t.basis.get_scale().is_equal_approx(Vector3.ONE):
		errors.append(item.path + ": GridMap requer MeshLibrary e escala unitária")
		return
	var proxy := MeshInstance3D.new()
	var collider := CollisionShape3D.new()
	var cells := grid.get_used_cells()
	cells.sort()
	item.grid = []
	item.collision_layer = grid.collision_layer
	item.collision_mask = grid.collision_mask
	d.kind = 0
	d.shapes = []
	d.meshes = []
	var ids := lib.get_item_list()
	for cell in cells:
		var id := grid.get_cell_item(cell)
		if not ids.has(id):
			errors.append(item.path + ": célula sem item " + str(cell))
			break
		var basis := grid.get_basis_with_orthogonal_index(grid.get_cell_item_orientation(cell))
		var at := Transform3D(basis * grid.cell_scale, grid.map_to_local(cell))
		proxy.mesh = lib.get_item_mesh(id)
		if proxy.mesh:
			var before: int = renderer.objects.size()
			renderer._mesh(proxy, t * at * lib.get_item_mesh_transform(id), item.path, Color.WHITE, true)
			if renderer.objects.size() > before:
				item.grid.append(renderer.objects.pop_back())
				renderer.meshes.pop_back()
				renderer.transforms.pop_back()
		var shapes := lib.get_item_shapes(id)
		for i in range(0,shapes.size(),2):
			collider.shape = shapes[i]
			collider.transform = at * shapes[i+1]
			if collider.shape is WorldBoundaryShape3D or collider.shape is HeightMapShape3D:
				errors.append(item.path + ": forma da MeshLibrary sem suporte " + collider.shape.get_class())
				break
			var part := shape(collider, item.path, true)
			# Orthogonal permutations of box axes are still aligned to the grid.
			# Keep arbitrary rotations intact, including those in the library.
			if collider.shape is BoxShape3D:
				var axes := collider.transform.basis.orthonormalized()
				if axes.x == axes.x.round() and axes.y == axes.y.round() and axes.z == axes.z.round():
					part.half = vec((axes * Vector3(part.half[0], part.half[1], part.half[2])).abs())
					part.r = [0, 0, 0]
			d.shapes.append(part)
		if not errors.is_empty():
			break
	if not d.shapes.is_empty():
		item.body3 = d
	collider.free()
	proxy.free()
