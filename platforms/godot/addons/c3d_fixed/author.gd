@tool
extends RefCounted
## Converte a arvore do editor para unidades da C3D antes do empacotamento.
const StateProp = preload("state_prop.gd")
const Encounter = preload("encounter.gd")
const FloorMap = preload("floor_map.gd")
const PathTrack = preload("path_track.gd")
const Timeline = preload("timeline.gd")
var errors: PackedStringArray = []


func xyz(p: Vector3) -> Array:
	return [p.x, -p.z, p.y]


func xy(p: Vector3) -> Array:
	return [p.x, -p.z]


func transform_of(node: Node3D, root: Node3D) -> Transform3D:
	var value := node.transform
	var parent: Node3D = node.get_parent_node_3d()
	while parent != null and parent != root:
		value = parent.transform * value
		parent = parent.get_parent_node_3d()
	return value


func target(node: Node3D, root: Node3D, door: int, item: int) -> Array:
	var pos := transform_of(node,root).origin
	var center: Vector2 = node.center(pos)
	var warnings: PackedStringArray = node._get_configuration_warnings()
	for warning in warnings:
		errors.append("%s/%s: %s" % [root.name,node.name,warning])
	if center.x < 0 or center.y < 0 or center.x > root.dimensions.x or center.y > root.dimensions.y:
		errors.append("%s/%s: centro de interacao fora da sala" % [root.name,node.name])
	return [str(node.name),center.x,center.y,node.reach,node.free_radius,node.priority,door,item]


func room(root: Node3D) -> Dictionary:
	var result := {"name": str(root.name), "title": root.title, "size": [root.dimensions.x, root.dimensions.y],
		"ambient": root.ambient.to_rgba32() >> 8, "solids": [], "views": [], "lights": [],
		"targets": [], "doors": [], "spots": {}, "foes": [], "items": [], "surge": [], "species": []}
	for shape in root.get_node("Obstaculos").get_children():
		if shape.disabled:
			continue
		var t := transform_of(shape, root)
		if not shape.shape is BoxShape3D or not t.basis.is_equal_approx(Basis.IDENTITY):
			errors.append(str(shape.name) + ": caixa alinhada sem escala obrigatoria")
			continue
		var half: Vector3 = shape.shape.size * 0.5
		result.solids.append([t.origin.x-half.x, -t.origin.z-half.z, t.origin.x+half.x, -t.origin.z+half.z])
	var region := root.get_node_or_null("Navegacao") as FloorMap
	if root.has_node("Navegacao"):
		var floor_data := region.build(root.dimensions,result.solids) if region else {}
		if floor_data.is_empty() or floor_data.corners.size()>32:
			errors.append(str(root.name)+": confira Navegacao, malha, raio, camada e conexoes de borda.")
		else:
			floor_data.cost = distances(floor_data)
			result.navigation = floor_data
	for camera in root.get_node("Cameras").get_children():
		var t := transform_of(camera, root)
		var zone: Rect2 = camera.zone
		if not zone.has_area() or camera.projection != Camera3D.PROJECTION_PERSPECTIVE or camera.keep_aspect != Camera3D.KEEP_HEIGHT:
			errors.append(str(camera.name) + ": zona ou projecao invalida")
		result.views.append({"name": str(camera.name), "eye": xyz(t.origin), "right": xyz(t.basis.x),
			"up": xyz(t.basis.y), "fwd": xyz(-t.basis.z), "focal": 0.375 / tan(deg_to_rad(camera.fov) / 2),
			"zone": [[zone.position.x, zone.position.y, zone.end.x, zone.end.y]], "plate": camera.plate, "depth": camera.depth})
	for light in root.get_node("Luzes").get_children():
		if light.visible:
			result.lights.append({"at": xyz(transform_of(light, root).origin),
				"color": light.light_color.to_rgba32() >> 8, "power": light.light_energy})
	for door in root.get_node("Saidas").get_children():
		var data := {"to": str(door.destination), "at": xy(transform_of(door, root).origin),
			"spawn": xy(door.spawn) + [door.heading]}
		if door.key:
			data.lock = str(door.key)
		result.targets.append(target(door,root,result.doors.size(),-1))
		result.doors.append(data)
	for point in root.get_node("Pontos").get_children():
		result.targets.append(target(point,root,-1,point.indice))
		result.spots[str(point.name)] = xyz(transform_of(point, root).origin)
		if point.item:
			result.items.append([point.indice, str(point.name), str(point.item), point.quantidade])
	for foe in root.get_node("Encontros").get_children():
		var t := transform_of(foe, root)
		var entry := xy(t.origin) + [rad_to_deg(t.basis.get_euler().y)]
		if foe is Encounter:
			for warning in foe._get_configuration_warnings():
				errors.append("%s/%s: %s" % [root.name,foe.name,warning])
			var route := foe.get_node_or_null("Ronda")
			if route:
				if not result.has("patrol"):
					result.patrol = {}
				var slot := "surge" if foe.mare_alta else str(result.foes.size())
				result.patrol[slot] = patrol(root,route,result.solids,t.origin)
			if foe.perception > 0:
				if not result.has("perception"):
					result.perception = {}
				var key := "surge" if foe.mare_alta else str(result.foes.size())
				result.perception[key] = foe.perception
		if foe.apos_item >= 0:
			entry.append(foe.apos_item)
		if foe.mare_alta:
			if result.surge:
				errors.append(str(root.name) + ": uma criatura extra por mare")
			result.surge = entry
			result.surge_species = foe.especie
		else:
			result.foes.append(entry)
			result.species.append(foe.especie)
	var objects := root.get_node_or_null("Objetos")
	if objects:
		result.props = []
		for node in objects.get_children():
			var label := "%s/%s: " % [root.name,node.name]
			if not node is StateProp:
				errors.append(label + "use state_prop.gd na instancia")
				continue
			for warning in node._get_configuration_warnings():
				errors.append(label + warning)
			var t := transform_of(node,root)
			var size := t.basis.get_scale().x
			var yaw := t.basis.get_euler().y
			if size <= 0 or not t.is_finite() or not t.basis.is_equal_approx(Basis(Vector3.UP,yaw).scaled(Vector3.ONE * size)):
				errors.append(label + "use rotacao Y e escala positiva uniforme")
				continue
			result.props.append({"scene":node.scene_file_path, "at":xyz(t.origin),
				"yaw":rad_to_deg(yaw), "scale":size, "flag":str(node.flag), "clip":str(node.clip)})
	return result


func actor(root: Node3D) -> Dictionary:
	var rig := root.get_node("Esqueleto") as Skeleton3D
	var player := root.get_node("AnimationPlayer") as AnimationPlayer
	var body := rig.get_node("Modelo") as MeshInstance3D
	var count := rig.get_bone_count()
	var data := {"bones": [], "vertices": [], "faces": [], "clips": {}, "timeline": Timeline.read(root, errors)}
	for b in count:
		var rest := rig.get_bone_rest(b)
		if not rest.basis.is_equal_approx(Basis.IDENTITY):
			errors.append(rig.get_bone_name(b) + ": mantenha os eixos de repouso da C3D")
		data.bones.append([rig.get_bone_name(b), rig.get_bone_parent(b), xyz(rest.origin)])
	if body.mesh.get_surface_count() != 1 or not body.transform.is_equal_approx(Transform3D.IDENTITY):
		errors.append(str(root.name) + ": use uma superficie no espaco do esqueleto")
		return {}
	var arrays := body.mesh.surface_get_arrays(0)
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var colors: PackedColorArray = arrays[Mesh.ARRAY_COLOR]
	for i in arrays[Mesh.ARRAY_VERTEX].size():
		var b: int = arrays[Mesh.ARRAY_BONES][i * 4]
		if not is_equal_approx(arrays[Mesh.ARRAY_WEIGHTS][i * 4], 1.0):
			errors.append(str(root.name) + ": cada vertice deve pertencer a um unico osso")
			return {}
		var point: Vector3 = arrays[Mesh.ARRAY_VERTEX][i] - rig.get_bone_global_rest(b).origin
		data.vertices.append([xyz(point), xyz(arrays[Mesh.ARRAY_NORMAL][i]), b])
	var both: PackedInt32Array = body.get_meta("dupla_face", PackedInt32Array())
	if arrays[Mesh.ARRAY_TEX_UV] != null:
		var mat := body.material_override as ShaderMaterial
		if not mat or not mat.get_shader_parameter("tijolos") is Texture2D:
			errors.append(str(root.name) + ": falta a textura tijolos da maquete")
			return {}
		var image: Image = mat.get_shader_parameter("tijolos").get_image()
		image.clear_mipmaps()
		image.convert(Image.FORMAT_RGB8)
		data.texture = [image.get_width(), image.get_height(), Marshalls.raw_to_base64(image.get_data())]
		data.uv = []
		for uv in arrays[Mesh.ARRAY_TEX_UV]:
			data.uv.append([roundi(uv.x * 2048),roundi(uv.y * 2048)] if uv.y >= -0.5 else null)
	var glow: PackedInt32Array = body.get_meta("faces_emissivas", PackedInt32Array())
	for i in range(0, indices.size(), 3):
		var c := colors[indices[i]]
		data.faces.append([indices[i], indices[i+2], indices[i+1],
			[roundi(c.r*c.r*255), roundi(c.g*c.g*255), roundi(c.b*c.b*255)], int(i/3 in glow) | (int(i/3 in both) << 1)])
	for key in player.get_animation_list():
		if key == &"RESET":
			continue
		var anim := player.get_animation(key)
		var fps := Timeline.fps(anim)
		var loop := anim.loop_mode == Animation.LOOP_LINEAR
		var frames := Timeline.frames(anim)
		var tracks := {}
		var pos := -1
		for track in anim.get_track_count():
			if not anim.track_is_enabled(track) or not anim.track_get_key_count(track):
				continue
			var path := anim.track_get_path(track)
			if path.get_concatenated_names() != rig.name:
				errors.append(str(key) + ": trilha fora do esqueleto " + str(path))
				continue
			var b := rig.find_bone(path.get_concatenated_subnames())
			if b >= 0 and anim.track_get_type(track) == Animation.TYPE_ROTATION_3D:
				tracks[b] = track
			elif b == 0 and anim.track_get_type(track) == Animation.TYPE_POSITION_3D:
				pos = track
			else:
				errors.append(str(key) + ": trilha sem suporte " + str(path))
		var rows := []
		for i in frames:
			var t := i * anim.length / (frames if loop else frames-1)
			var delta := Vector3.ZERO
			if pos >= 0:
				delta = anim.position_track_interpolate(pos, t) - rig.get_bone_rest(0).origin
			var row := xyz(delta)
			for b in count:
				var angles := Vector3.ZERO
				if b in tracks:
					var q := anim.rotation_track_interpolate(tracks[b], t)
					angles = Basis(q).get_euler(EULER_ORDER_YZX)
				row.append_array(xyz(angles))
			rows.append(row)
		data.clips[key] = [fps, loop, rows]
	return data


## Areas de toque independentes no plano logico do jogo. Nao exige _ready().
func controls(panel: Control, minimum: Dictionary, bounds: Array[Rect2]) -> Dictionary:
	var rectangles := {}
	for id in minimum:
		var node := panel.get_node_or_null(NodePath(id)) as Control
		if not node or not node.visible or node.get_parent() != panel:
			errors.append(id + ": falta um Control visivel no painel")
			continue
		# PackedScene fora da arvore ainda nao atualizou as ancoras.
		var lo := panel.size * Vector2(node.anchor_left,node.anchor_top) + Vector2(node.offset_left,node.offset_top)
		var hi := panel.size * Vector2(node.anchor_right,node.anchor_bottom) + Vector2(node.offset_right,node.offset_bottom)
		var rect := Rect2(lo,hi-lo)
		var size: Vector2 = minimum[id]
		if node.rotation != 0 or node.scale != Vector2.ONE or rect.position != rect.position.round() or rect.size != rect.size.round():
			errors.append(id + ": use pixels inteiros, sem rotacao ou escala")
		if rect.size.x < size.x or rect.size.y < size.y or rect.size.x < node.custom_minimum_size.x or rect.size.y < node.custom_minimum_size.y:
			errors.append(id + ": area minima de %d x %d" % [size.x, size.y])
		if not bounds.any(func(area: Rect2) -> bool: return area.encloses(rect)):
			errors.append(id + ": controle fora da area reservada")
		for other in rectangles:
			if rect.intersects(rectangles[other]):
				errors.append(id + ": sobreposicao com " + other)
		rectangles[id] = rect
	return rectangles


# Amostras no plano da sala. O dispositivo interpola dois pontos por passo.
func patrol(root: Node3D, route: Node, solids: Array, start: Vector3) -> Dictionary:
	var label := "%s/%s/Ronda: " % [root.name,route.get_parent().name]
	var player := route.get_node_or_null("AnimationPlayer") as AnimationPlayer
	var guide := route.get_node_or_null("Guia") as PathFollow3D
	if not route is Path3D or route.top_level or not guide or not player or not player.active \
			or player.callback_mode_process != AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL \
			or player.get_node_or_null(player.root_node) != route or not player.has_animation(player.autoplay):
		errors.append(label + "use Path3D, Guia (PathFollow3D) e AnimationPlayer manual com autoplay.")
		return {}
	var clip := player.get_animation(player.autoplay)
	if clip.get_track_count() != 1 or not clip.track_is_enabled(0) or clip.loop_mode == Animation.LOOP_NONE \
			or clip.track_get_path(0).get_concatenated_names() != &"Guia" \
			or not is_finite(player.speed_scale) or player.speed_scale <= 0 or clip.length > 20:
		errors.append(label + "use uma trilha ciclica para Guia de ate 20 s, com velocidade positiva.")
		return {}
	var issue := PathTrack.validate(guide,clip,0)
	if issue:
		errors.append(label + issue)
		return {}
	var world := transform_of(route,root)
	var count := maxi(2,ceili(clip.length*20))
	var points := []
	var previous := start
	const RADIUS := 0.28
	for i in range(count+1):
		var point := world * PathTrack.position_at(guide,clip,0,clip.length*i/count)
		if not point.is_finite() or absf(point.y-start.y) > 0.001 or (i == 0 and not point.is_equal_approx(start)) \
				or point.x < RADIUS or point.x > root.dimensions.x-RADIUS or -point.z < RADIUS or -point.z > root.dimensions.y-RADIUS:
			errors.append(label + "a curva deve partir do encontro e ficar no piso da sala.")
			return {}
		if point.distance_to(previous)*count*player.speed_scale > 3.0*clip.length:
			errors.append(label + "reduza a velocidade da ronda para ate 3 m/s.")
			return {}
		for box in solids:
			var bounds := AABB(Vector3(box[0],-1,-box[3]),Vector3(box[2]-box[0],2,box[3]-box[1])).grow(RADIUS)
			if bounds.intersects_segment(previous,point) != null:
				errors.append(label + "trajeto obstruido no trecho %d." % i)
				return {}
		points.append([snappedf(point.x,0.001),snappedf(-point.z,0.001)])
		previous = point
	return {"points": points, "rate": count*player.speed_scale/clip.length, "ping": clip.loop_mode == Animation.LOOP_PINGPONG}


# Distancias entre esquinas em milimetros. A placa so liga as duas pontas moveis.
func distances(floor_data: Dictionary) -> Array:
	var points: Array = floor_data.corners
	var n := points.size()
	var costs := []
	var walls := []
	for q in floor_data.walls:
		walls.append(AABB(Vector3(q[0],-1,q[1]),Vector3(q[2]-q[0],2,q[3]-q[1])).grow(-0.001))
	for a in points:
		var start := Vector3(a[0],0,a[1])
		for b in points:
			var end := Vector3(b[0],0,b[1])
			var cost := roundi(start.distance_to(end)*1000)
			for wall in walls:
				if wall.intersects_segment(start,end) != null:
					cost = -1
					break
			costs.append(cost)
	for k in n:
		for i in n:
			var first: int = costs[i*n+k]
			if first < 0: continue
			for j in n:
				var last: int = costs[k*n+j]
				if last >= 0 and (costs[i*n+j]<0 or first+last < costs[i*n+j]):
					costs[i*n+j] = first+last
	return costs
