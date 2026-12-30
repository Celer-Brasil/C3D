extends SceneTree

# Reproduzir o arraste e a borda de toque nos nomes originais do Input Map.
func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var game := (load("res://atol.tscn") as PackedScene).instantiate()
	root.add_child(game)
	current_scene = game
	var trace: Array = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("C3D_TOUCH_TRACE")))
	var start := Vector2.ZERO
	var down := false
	var dragged := false
	var actions := ["oeste", "leste", "norte", "sul"]
	var max_x := 0.0
	var max_z := 0.0
	var aviso := false
	var investida := false
	var defesa := false
	var salva := false
	var movimento := Vector3.ZERO
	var cascos := {}
	var motor := false
	var frota := ["CorsarioLeste", "CorsarioOeste", "CorsarioNorte"]
	var taticas := 0
	var trechos := 0
	var tempestade := false
	var vento_lateral := false
	var state := root.get_node("Expedicao")
	var chuva := false
	var noite := false
	var amanheceu := false
	var raio := false
	await physics_frame
	for point in trace:
		Input.action_release("interagir")
		var axis := Vector2.ZERO
		if point != null:
			var pos := Vector2(point[0], point[1])
			if not down:
				start = pos
				dragged = false
			down = true
			axis = (pos - start).limit_length(72.0) / 72.0
			dragged = dragged or axis.length() > 0.12
		else:
			if down and not dragged:
				Input.action_press("interagir")
			down = false
		var strength := [-axis.x, axis.x, -axis.y, axis.y]
		for i in actions.size():
			if strength[i] > 0:
				Input.action_press(actions[i], strength[i])
			else:
				Input.action_release(actions[i])
		await physics_frame
		if current_scene:
			var fx = current_scene.get_node("Atmosfera")
			chuva = chuva or fx.chuva.emitting
			noite = noite or state.hora >= 12.0
			amanheceu = amanheceu or (noite and state.hora > 31.0)
			raio = raio or state.idade_raio < 0.24
		if current_scene and current_scene.name == "Praia":
			aviso = aviso or current_scene.get_node("HUD/Alerta").text == "Desvie!"
			for nome in ["SiriLeste", "SiriOeste"]:
				var siri = current_scene.get_node(nome)
				investida = investida or siri.fase == 2
				defesa = defesa or (siri.fase == 3 and siri.tempo > 1.35)
		if current_scene and current_scene.name == "Atol":
			tempestade = tempestade or (state.temporal > 0.95 and state.vento.length() > 2.0)
			for nome in frota:
				var navio = current_scene.get_node(nome)
				taticas |= 1 << navio.tatica
				trechos = maxi(trechos, navio.trechos)
			var bala = current_scene.get_node("Bala")
			if bala.tempo > 0.0:
				var desvio: Vector3 = bala.position - bala.origem - bala.direcao * (bala.duracao - bala.tempo)
				vento_lateral = vento_lateral or absf(desvio.dot(Vector3(-bala.direcao.z, 0, bala.direcao.x).normalized())) > 0.04
			for caminho in ["Barco/Lancha", "CorsarioLeste/Vela", "CorsarioOeste/Vela", "CorsarioNorte/Vela"]:
				var casco: MeshInstance3D = current_scene.get_node(caminho)
				var resposta := Vector3(casco.position.y, casco.rotation.x, casco.rotation.z).abs()
				movimento = movimento.max(resposta)
				if resposta.length() > 0.05:
					cascos[caminho] = true
			var acessorio: MeshInstance3D = current_scene.get_node("Motor")
			if acessorio.visible:
				var lancha: MeshInstance3D = current_scene.get_node("Barco/Lancha")
				if not acessorio.global_transform.is_equal_approx(lancha.global_transform):
					push_error("Motor separado do casco")
				motor = true
			if current_scene.get_node("Brasa").visible and current_scene.get_node("BrasaOeste").visible and current_scene.get_node("BrasaNorte").visible:
				salva = true
			max_x = maxf(max_x, current_scene.get_node("Barco").position.x)
			max_z = maxf(max_z, current_scene.get_node("Barco").position.z)
	game = current_scene
	print("CLIMA ", JSON.stringify([chuva, raio, noite, amanheceu]))
	print("FROTA ", JSON.stringify([taticas, trechos, tempestade, vento_lateral, state.casco,
			state.abalroamentos, state.resgates, game.get_node("CorsarioNorte").casco]))
	print("SALVA ", salva)
	print("FLUTUA ", JSON.stringify([cascos.size(), movimento.x, movimento.y, movimento.z, motor]))
	print("SIRIS ", JSON.stringify([aviso, investida, defesa]))
	print("CARGA ", JSON.stringify([state.madeira, state.pedra, state.ferro, state.machado,
			state.picareta, state.nivel, state.ilha]))
	if game and game.name == "Atol":
		var pos: Vector3 = game.get_node("Barco").position
		print("ATOL ", JSON.stringify([pos.x, pos.z, game.achados, game.get_node("HUD/Bussola").text,
				game.get_node("Barco/Lancha").rotation.y, max_x, max_z, state.entregue, state.escudos,
				game.get_node("MinaLeste").position.x, game.get_node("MinaOeste").position.x,
				game.get_node("MinaLeste").position.z, game.get_node("MinaOeste").position.z]))
	quit()
