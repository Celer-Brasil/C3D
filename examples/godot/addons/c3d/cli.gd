extends SceneTree

const Exporter = preload("exporter.gd")


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	# --report ARQUIVO.json grava erros, avisos, runtime e otimizacoes automaticas.
	var at := args.find("--report")
	if at >= 0:
		if at + 1 >= args.size():
			push_error("Uso: --report ARQUIVO.json")
			quit(2)
			return
		OS.set_environment("C3D_REPORT", args[at + 1])
		args.remove_at(at + 1)
		args.remove_at(at)
	var check := args.has("--check")
	if check:
		args.remove_at(args.find("--check"))
	var preview := args.has("--preview")
	if preview:
		args.remove_at(args.find("--preview"))
	var port := ""
	var destination := ""
	var zip := args.find("--zip")
	if zip >= 0:
		if zip+1 == args.size() or not args[zip+1].ends_with(".zip") or check or preview or args.has("--deploy"):
			quit(2)
			return
		destination = args[zip+1]
		args.remove_at(zip+1)
		args.remove_at(zip)
	var ms := 0
	var option := "--ms" if preview else "--deploy"
	var idx := args.find(option)
	if idx >= 0 and idx + 1 < args.size():
		var value := args[idx + 1]
		if preview:
			ms = value.to_int() if value.is_valid_int() else -1
		else:
			port = value.strip_edges()
		args.remove_at(idx)
		args.remove_at(idx)
	if (check and (preview or idx >= 0)) or args.size() > 1 or (idx >= 0 and not preview and port.is_empty()) or ms < 0:
		push_error("Uso: -- [res://cena.tscn] [--check | --preview [--ms N] | --deploy PORTA] [--report ARQUIVO.json]")
		quit(2)
		return
	var path: String = ProjectSettings.get_setting("application/run/main_scene", "") if args.is_empty() else args[0]
	# Uma cena parcial sem GLB pode manter colisoes invisiveis.
	var monitor := Exporter.ErrorMonitor.new()
	OS.add_logger(monitor)
	# A detached scene can construct helper nodes before _ready parents them.
	var existing := Node.get_orphan_node_ids()
	var scene := load(path) as PackedScene
	# Nao inserir na arvore: nao executar _ready nem iniciar o jogo.
	var root := scene.instantiate() if scene else null
	OS.remove_logger(monitor)
	if not root or monitor.failed:
		if root:
			root.free()
		push_error("C3D: cena ou dependencias indisponiveis. Execute godot --headless --import no projeto.")
		quit(1)
		return
	var ok := Exporter.new().build(root, preview, port, ms, destination, false, check)
	root.free()
	for id in Node.get_orphan_node_ids():
		if not id in existing and is_instance_id_valid(id):
			var node := instance_from_id(id) as Node
			if node and not node.get_parent() and not node.is_inside_tree():
				node.free()
	quit(0 if ok else 1)
