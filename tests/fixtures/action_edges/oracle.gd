extends SceneTree

var game

func _initialize():
	game = load("res://main.tscn").instantiate()
	root.add_child(game)

func _process(_delta):
	if game.frames == 20:
		# SceneTree runs before the nodes. Discard physics of the 21st frame.
		var samples: Array = game.trace
		while samples.back() >= 100:
			samples.pop_back()
		print("TRACE ", JSON.stringify(samples))
		return true
	return false
