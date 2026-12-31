extends SceneTree
## Gera o icon.png da Loja a partir de icon.svg.
##   godot --headless --path JOGO -s /abs/examples/icon.gd -- saida.png


func _initialize() -> void:
	var argv: PackedStringArray = OS.get_cmdline_user_args()
	var image: Image = (load("res://icon.svg") as Texture2D).get_image()
	image.resize(128, 128, Image.INTERPOLATE_LANCZOS)
	image.save_png(argv[0])
	quit()
