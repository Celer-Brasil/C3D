extends SceneTree

const Exporter = preload("res://addons/c3d/exporter.gd")

var failed := false


func check(ok: bool, label: String) -> void:
	if not ok:
		push_error(label)
		failed = true


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var scene := (load("res://docas.tscn") as PackedScene).instantiate()
	# A camera e o sensor precisam acompanhar o novo indice do personagem.
	var camera := scene.get_node("Camera")
	var actor := scene.get_node("Piloto")
	camera.owner = null
	camera.reparent(actor, false)
	var sensor := Area3D.new()
	var volume := CollisionShape3D.new()
	volume.shape = BoxShape3D.new()
	sensor.add_child(volume)
	scene.add_child(sensor)
	var exporter := Exporter.new()
	var data := exporter.extract(scene)
	check(exporter.errors.is_empty(), str(exporter.errors))
	check(data.objects.size() == 4 and data.objects[0].has("radius"), "Personagem")
	var bird: Dictionary = data.objects[1]
	check(bird.bones.size() == 5 and bird.clip.samples.size() == 48, "Ossos e duracao")
	check(bird.surfaces[0].colors.size() == bird.surfaces[0].joints.size(), "Cor por vertice")
	check(data.objects[2].particles.items.size() == 27 and data.objects[3].particles.items.size() == 18, "Emissores")
	var lantern: Array = data.scenery.filter(func(o): return o.path.ends_with("/Lanterna"))
	check(lantern.size() == 1 and lantern[0].surfaces[0].glow, "Material emissivo")
	var gull := scene.get_node("Gaivota") as Node3D
	var rig := gull.get_node("Esqueleto") as Skeleton3D
	var player := gull.get_node("AnimationPlayer") as AnimationPlayer
	gull.owner = null
	gull.reparent(root, false)
	player.play("voo")
	for ms in [0, 800]:
		player.seek(ms * 0.001, true)
		rig.force_update_all_bone_transforms()
		for bone in rig.get_bone_count():
			var pos := rig.global_transform * rig.get_bone_global_pose(bone).origin
			print("REF_JOINT ", ms, " ", bone, " ", pos.x, " ", pos.y, " ", pos.z)
	gull.reparent(scene, false)
	check(data.cameras[0].follow == 0 and data.events.areas[0].slots == [0], "Camera e sensor")
	check(data.environment.background == 0x103c65 and data.environment.ambient == 0x8198c4, "Ambiente")
	var spots: Array = data.lights.filter(func(l): return l.type == "spot")
	check(spots.size() == 1 and spots[0].outer == 27 and spots[0].inner < 27, "Facho")
	var caps: Array = data.scenery.filter(func(o): return o.path.begins_with("Docas/Balizas["))
	check(caps.size() == 9 and caps[0].at != caps[1].at, "Transformacoes MultiMesh")
	check(caps[0].surfaces[0].color == 0xffcb56 and caps[-1].surfaces[0].color == 0x83fff7, "Cores")
	# O andar de cima nao bloqueia o jogador. Uma carga girada troca largura por profundidade.
	check(data.solids.size() == 12, "Altura das cargas")
	var rotated: Array = data.solids.filter(func(b): return is_equal_approx(b[2]-b[0], 0.97) and is_equal_approx(b[3]-b[1], 0.74))
	check(rotated.size() == 2, "Rotacao da caixa da biblioteca")
	var mesh: MultiMesh = scene.get_node("Balizas").multimesh
	mesh.visible_instance_count = 2
	var grid: GridMap = scene.get_node("Trapiche")
	grid.collision_layer = 2
	var partial := Exporter.new().extract(scene)
	check(partial.scenery.size() == data.scenery.size()-7 and partial.solids.size() == 9, "Visibilidade e mascara")
	grid.rotation.y = 0.45
	var invalid := Exporter.new()
	invalid.extract(scene)
	check(not invalid.errors.is_empty() and "alinhe" in str(invalid.errors), "Caixa obliqua")
	scene.free()
	var physics := preload("res://addons/c3d/physics.gd").new()
	var boxes: Array[Array] = []
	for i in 125:
		if i != 71:
			boxes.append([i, 1, i+1, 2])
	check(physics._strips(boxes, 0) == [[0,1,71.0,2], [72,1,125.0,2]], "Preservar a passagem")
	quit(int(failed))
