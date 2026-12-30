extends SceneTree

func _initialize() -> void:
	verify.call_deferred()


func verify() -> void:
	var state := root.get_node("Expedicao")
	var game = load("res://atol.tscn").instantiate()
	root.add_child(game)
	current_scene = game
	var p := Vector3(12.0, 0.42, 10.0)
	game.barco.position = p
	state.tempo_mar = 4.0
	state.clima(0.02, p)
	assert(state.aviso_raio > 1.1 and not state.descarga)
	var fora := p + Vector3(2.1, 0.0, 0.0)
	state.clima(1.0, fora)
	assert(state.alvo_raio == p and not state.descarga)
	assert(state.atingido(p + Vector3(2.0, -1.0, 0.0)) and not state.atingido(fora))
	game.boreste.position = p
	game.bombordo.position = p + Vector3(-7.0, 0, 0)
	game.leste.position = p
	game.barco.position = fora
	state.clima(0.16, fora)
	assert(state.descarga)
	game._process(0.02)
	assert(game.boreste.casco == 1 and game.bombordo.casco == 2)
	assert(game.leste.atordoada > 3.9 and state.escudos == 3)
	state.clima(0.02, fora)
	game._process(0.02)
	assert(not state.descarga and game.boreste.casco == 1)
	game.barco.position = p + Vector3(0, 0, 1.96)
	state.descarga = true
	game._process(0.02)
	assert(state.escudos == 2 and state.casco == 5 and state.ferro == 1)
	state.escudos = 0
	game.protecao = 0.0
	state.descarga = true
	game._process(0.02)
	assert(state.casco == 4 and state.ferro == 1)
	game.barco.position = game.PORTO
	state.alvo_raio = game.PORTO
	game.protecao = 0.0
	game.barco.avaria = 0.0
	state.descarga = true
	game._process(0.02)
	assert(state.casco == 4)
	game.free()
	var beach = load("res://praia.tscn").instantiate()
	root.add_child(beach)
	current_scene = beach
	assert(not state.descarga and state.aviso_raio == 0.0)
	state.alvo_raio = beach.jogador.position
	beach.leste.position = state.alvo_raio
	state.aviso_raio = 0.01
	beach._process(0.02)
	assert(beach.leste.fase == 3 and state.escudos == 2)
	beach.imune = 0.0
	beach.jogador.position = beach.oficina.position
	state.alvo_raio = beach.jogador.position
	state.aviso_raio = 0.01
	beach._process(0.02)
	assert(state.escudos == 2)
	print("DESCARGAS OK")
	quit()
