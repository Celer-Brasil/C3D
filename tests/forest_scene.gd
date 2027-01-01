extends SceneTree

func _initialize() -> void:
	var tree = load("res://bosque.tscn").instantiate()
	var exporter = load("res://addons/c3d/exporter.gd").new()
	var data = exporter.extract(tree)
	var f := FileAccess.open(OS.get_cmdline_user_args()[0],FileAccess.WRITE)
	f.store_string(JSON.stringify(data,"",true,true))
	f.close()
	tree.free()
	quit(0 if exporter.errors.is_empty() else 1)
