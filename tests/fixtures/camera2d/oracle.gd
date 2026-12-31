extends SceneTree

# Uso: godot --headless --path <projeto> -s <este arquivo> -- res://main.tscn [quadros]
# Roda a cena por N quadros e imprime "TRACE " + JSON (ver observer.gd).


func _initialize():
	call_deferred("run")


func run():
	var args := OS.get_cmdline_user_args()
	var steps := int(args[1]) if args.size() > 1 else 10
	# Em headless a janela tem 64 x 64. A câmera limita pelo tamanho do viewport;
	# usa o tamanho lógico do projeto, o mesmo que vira data.size no exportador.
	root.size = Vector2i(ProjectSettings.get_setting("display/window/size/viewport_width"),
			ProjectSettings.get_setting("display/window/size/viewport_height"))
	var game = load(args[0]).instantiate()
	root.add_child(game)
	var cam: Camera2D = game.get_node("Cam")
	var observer := Node.new()
	observer.set_script(load("res://observer.gd"))
	observer.set("cam", cam)
	observer.set("steps", steps)
	# Quadro 0: a posição da cena antes de qualquer _process.
	cam.force_update_scroll()
	observer.set("first", cam.get_screen_center_position())
	root.add_child(observer)
