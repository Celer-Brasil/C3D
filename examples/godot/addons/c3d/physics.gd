@tool
extends RefCounted

var areas: Array[Dictionary] = []
var walls: Array[Dictionary] = []
var solids: Array[Array] = []
var errors: PackedStringArray = []
var actors: Dictionary = {}


func wall(shape_data: Shape3D, world: Transform3D, layer: int, path: String) -> void:
	if not shape_data is BoxShape3D:
		errors.append(path + ": use BoxShape3D nos obstaculos.")
		return
	# Permutar os eixos em quartos de volta e valido ate para caixas assimetricas.
	if is_zero_approx(world.basis.determinant()):
		errors.append(path + ": escala nula no obstaculo.")
		return
	for axis: Vector3 in [world.basis.x, world.basis.y, world.basis.z]:
		var v := axis.normalized().abs()
		if not (v.is_equal_approx(Vector3.RIGHT) or v.is_equal_approx(Vector3.UP) or v.is_equal_approx(Vector3.BACK)):
			errors.append(path + ": alinhe a caixa aos eixos.")
			return
	var box := shape_data as BoxShape3D
	walls.append({"bounds": world * AABB(-box.size * 0.5, box.size), "layer": layer})


func shape(node: CollisionShape3D, world: Transform3D, path: String) -> void:
	if node.disabled or not node.shape:
		return
	var body := node.get_parent()
	var scale := world.basis.get_scale().abs()
	if body is Area3D:
		var area := {"path": path.get_base_dir(), "mask": body.collision_mask,
			"center": [world.origin.x, world.origin.y, world.origin.z]}
		if not world.basis.is_equal_approx(Basis.IDENTITY):
			errors.append(path + ": use area sem escala ou rotacao.")
			return
		if node.shape is SphereShape3D:
			area.radius = node.shape.radius
		elif node.shape is BoxShape3D:
			var half: Vector3 = node.shape.size * 0.5
			area.half = [half.x, half.y, half.z]
		else:
			errors.append(path + ": use SphereShape3D ou BoxShape3D na area.")
			return
		areas.append(area)
	elif body is StaticBody3D:
		wall(node.shape, world, body.collision_layer, path)
	elif body is CharacterBody3D:
		if actors.has(body) or not (node.shape is CapsuleShape3D or node.shape is SphereShape3D) \
				or not scale.is_equal_approx(Vector3.ONE) or not node.position.is_zero_approx() \
				or not world.basis.y.is_equal_approx(Vector3.UP):
			errors.append(path + ": use uma capsula ou esfera centrada sem escala por personagem.")
			return
		var center := world.origin
		var radius: float = node.shape.radius
		var height: float = node.shape.height if node.shape is CapsuleShape3D else 2 * radius
		actors[body] = {"center": center, "radius": radius, "height": height, "slot": -1}
		if radius < 0.05 or radius > 2 or maxf(absf(center.x), absf(center.z)) + radius >= 127.99:
			errors.append(path + ": raio de 0.05 a 2 m e personagem dentro de +/-128 m.")
	else:
		errors.append(path + ": corpo fisico nao suportado.")


# Unir somente faixas com a mesma largura. Uma porta ou recuo interrompe a faixa.
func _strips(boxes: Array[Array], axis: int) -> Array[Array]:
	var lanes := {}
	var other := 1 - axis
	for box in boxes:
		var key := Vector2(box[other], box[other+2])
		if not lanes.has(key):
			lanes[key] = []
		lanes[key].append(box)
	var result: Array[Array] = []
	for lane in lanes.values():
		lane.sort_custom(func(a: Array, b: Array) -> bool: return a[axis] < b[axis])
		var last: Array = []
		for box in lane:
			if last.is_empty() or box[axis] > last[axis+2]:
				last = box.duplicate()
				result.append(last)
			else:
				last[axis+2] = maxf(last[axis+2], box[axis+2])
	return result


func finish(hero: Dictionary = {}) -> void:
	if actors.is_empty() and not areas.is_empty():
		errors.append("Area3D requer um CharacterBody3D.")
	for area in areas:
		area.slots = []
		for actor in actors:
			if actor.collision_layer & int(area.mask):
				area.slots.append(actors[actor].slot)
		area.enabled = not area.slots.is_empty()
	# O core compartilha as caixas estaticas. Recusar filtros divergentes.
	var first := true
	for actor in actors:
		var info: Dictionary = actors[actor]
		if info.slot < 0:
			errors.append(str(actor.name) + ": use uma malha visivel por personagem.")
		var boxes: Array[Array] = []
		for wall in walls:
			var box: AABB = wall.bounds
			if not (actor.collision_mask & int(wall.layer)) or box.end.y <= info.center.y - info.height * 0.5 + 0.0001 \
					or box.position.y >= info.center.y + info.height * 0.5 - 0.0001:
				continue
			boxes.append([-box.end.z, -box.end.x, -box.position.z, -box.position.x])
		if not first and boxes != solids:
			errors.append("Os personagens devem compartilhar os mesmos obstaculos estaticos.")
		first = false
		solids = boxes
	# The standalone Puppet hero has no CharacterBody3D in the source tree.
	if actors.is_empty() and not hero.is_empty():
		for wall in walls:
			var box: AABB = wall.bounds
			if not (int(hero.mask) & int(wall.layer)):
				continue
			if not wall.get("terrain",false) and (box.end.y <= hero.floor+.0001 or box.position.y >= hero.floor+1.8):
				continue
			solids.append([-box.end.z,-box.end.x,-box.position.z,-box.position.x])
	if solids.size() > 96:
		solids = _strips(_strips(solids, 0), 1)
	if solids.size() > 96:
		errors.append("Limite de 96 obstaculos apos unir caixas contiguas.")
