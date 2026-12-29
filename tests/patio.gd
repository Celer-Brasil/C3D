extends SceneTree

# Repete a trilha de toque da previa na fisica real, um ponto a cada 20 ms.
func _initialize() -> void:
	Engine.physics_ticks_per_second = 50
	_run.call_deferred()


func _run() -> void:
	var scene := (load("res://patio.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	current_scene = scene
	var trace: Array = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("C3D_TOUCH_TRACE")))
	var origin := Vector2(trace[0][0], trace[0][1])
	var actions := ["ui_left", "ui_right", "ui_up", "ui_down"]
	await physics_frame
	for point in trace:
		var delta := Vector2(point[0], point[1]) - origin
		var axis := delta.limit_length(72.0) / 72.0
		var strengths := [-axis.x, axis.x, -axis.y, axis.y]
		for i in actions.size():
			if strengths[i] > 0:
				Input.action_press(actions[i], strengths[i])
			else:
				Input.action_release(actions[i])
		await physics_frame
	scene = current_scene
	var pilot: Vector3 = scene.get_node("Piloto").position
	if scene.name == "Cais":
		print("CAIS ", JSON.stringify([pilot.z, scene.get_node("Piloto/Camera").global_position.z,
				scene.get_node("HUD/Objetivo").text]))
		await _finish()
		return
	print("PATIO ", JSON.stringify([pilot.x, pilot.z, scene.get_node("Destino").concluido,
			scene.get_node("Marcador").visible, scene.get_node("TracoLongo").visible,
			scene.get_node("TracoCurto").visible, scene.get_node("Destino/Tempo").time_left,
			(scene.get_node("Rotor") as Node3D).rotation.y,
			scene.has_node("Destino/Onda"), scene.get_node("Rotor").fator,
			scene.get_node("Destino/Onda").position.y if scene.has_node("Destino/Onda") else 0.0,
			scene.get_node("Patrulha").position.x, scene.get_node("HUD/Objetivo").text]))
	await _finish()


func _finish() -> void:
	# O mixer usa tempo real mesmo com --fixed-fps. Esperar depois da amostra.
	OS.delay_msec(180)
	await process_frame
	quit()
