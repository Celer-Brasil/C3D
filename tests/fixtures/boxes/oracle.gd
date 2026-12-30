extends SceneTree

func _initialize():
	call_deferred("run")

func run():
	var game = load("res://main.tscn").instantiate()
	root.add_child(game)
	for i in 120:
		await process_frame
		if game.done:
			print("TRACE ", JSON.stringify(game.trace))
			quit()
			return
	quit(1)
