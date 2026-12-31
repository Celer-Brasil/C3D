extends SceneTree
## Captura telas de um exemplo Godot para conferir o visual.
##   xvfb-run -a -s '-screen 0 1024x600x24' godot --path JOGO -s /abs/examples/shots.gd -- SAIDA QUADROS:METODO:ARG:NOME...
## Cada passo espera QUADROS, chama METODO(ARG) na cena atual (opcional) e salva NOME.png.

var _out: String = ""
var _steps: Array = []


func _initialize() -> void:
	var argv: PackedStringArray = OS.get_cmdline_user_args()
	_out = argv[0]
	for i in range(1, argv.size()):
		var parts: PackedStringArray = argv[i].split(":")
		_steps.append({
			"frames": int(parts[0]),
			"call": parts[1] if parts.size() > 1 else "",
			"arg": parts[2] if parts.size() > 2 else "",
			"name": parts[3] if parts.size() > 3 else "shot" + str(i),
		})
	call_deferred("_run")


func _run() -> void:
	var main: String = ProjectSettings.get_setting("application/run/main_scene")
	change_scene_to_packed(load(main) as PackedScene)
	await process_frame
	await process_frame
	for step in _steps:
		for i in range(step["frames"]):
			await process_frame
		if step["call"] != "":
			var values: Array = []
			if step["arg"] != "":
				values.append(str_to_var(step["arg"]))
			current_scene.callv(step["call"], values)
			await process_frame
			await process_frame
		var image: Image = root.get_viewport().get_texture().get_image()
		image.save_png(_out + "/" + step["name"] + ".png")
		print("SHOT ", step["name"])
	quit()
