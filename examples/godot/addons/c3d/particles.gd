@tool
extends RefCounted

# As trajetorias sao sorteadas uma vez na exportacao. No dispositivo restam
# posicao inicial, velocidade e gravidade, com um relogio comum por emissor.
const AXES := preload("animation.gd").AXES


static func vector(v: Vector3) -> Array:
	return [v.x, v.y, v.z]


static func extract(node: GeometryInstance3D, world: Transform3D, path: String, errors: PackedStringArray) -> Dictionary:
	var gpu := node is GPUParticles3D
	if not node.emitting:
		return {}
	var config = node.process_material if gpu else node
	if gpu and (not config is ParticleProcessMaterial or node.draw_passes != 1 or node.trail_enabled):
		errors.append(path + ": use ParticleProcessMaterial, um passe e sem trilha.")
		return {}
	var shape: int = config.emission_shape
	var mesh: Mesh = node.draw_pass_1 if gpu else node.mesh
	if not mesh or shape not in [CPUParticles3D.EMISSION_SHAPE_POINT, CPUParticles3D.EMISSION_SHAPE_BOX]:
		errors.append(path + ": escolha uma malha e emissao em ponto ou caixa.")
		return {}
	var amount: int = roundi(node.amount * node.amount_ratio) if gpu else node.amount
	if amount == 0:
		return {}
	if amount > 256 or node.lifetime < 0.001 or node.speed_scale < 0.0:
		errors.append(path + ": limite de 256 particulas, vida de pelo menos 1 ms e velocidade nao negativa.")
		return {}
	var rng := RandomNumberGenerator.new()
	rng.seed = node.seed if node.use_fixed_seed else path.hash()
	var direction: Vector3 = config.direction.normalized()
	if direction.is_zero_approx():
		direction = Vector3.UP
	var side := direction.cross(Vector3.RIGHT if absf(direction.x) < 0.9 else Vector3.UP).normalized()
	var up := direction.cross(side)
	var axes := AXES * world.basis
	var gravity: Vector3 = (axes if node.local_coords else AXES) * config.gravity
	var particles: Array[Array] = []
	var low: float = config.scale_min if gpu else config.scale_amount_min
	var high: float = config.scale_max if gpu else config.scale_amount_max
	if low < 0.0 or high <= 0.0:
		errors.append(path + ": use escalas positivas nas particulas.")
		return {}
	for i in amount:
		var start := Vector3.ZERO
		if shape == CPUParticles3D.EMISSION_SHAPE_BOX:
			start = Vector3(rng.randf_range(-1,1), rng.randf_range(-1,1), rng.randf_range(-1,1)) * config.emission_box_extents
		var azimuth := rng.randf() * TAU
		var slope := rng.randf_range(0.0, deg_to_rad(config.spread))
		var ray := direction * cos(slope) + (side * cos(azimuth) + up * sin(azimuth)) * sin(slope)
		var velocity := axes * ray * rng.randf_range(config.initial_velocity_min, config.initial_velocity_max)
		var phase: float = (i + rng.randf() * node.randomness) / amount * (1.0 - node.explosiveness)
		particles.append([vector(axes * start), vector(velocity), phase, rng.randf_range(low,high)])
	return {"mesh": mesh, "tint": config.color, "particles": {"items": particles,
		"gravity": vector(gravity), "lifetime": node.lifetime, "speed": node.speed_scale,
		"once": node.one_shot, "preprocess": node.preprocess}}
