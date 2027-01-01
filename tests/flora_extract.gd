extends SceneTree

func _initialize() -> void:
	var exporter = load("res://addons/c3d/exporter.gd").new()
	var script = load("res://addons/godot_flora/tree.gd")
	var grove := Node3D.new()
	grove.position = Vector3(1, 2, 3)
	for prop in script.get_script_property_list():
		if prop.name != "preset":
			continue
		for id in prop.hint_string.split(","):
			var tree = script.new()
			tree.name = id
			if id == "oak":
				tree.fields = {"trunk.height": 8.25}
				tree.override_seed = true
				tree.seed_value = -178945123
			tree.preset = id
			grove.add_child(tree)
	var result: Dictionary = exporter.extract(grove)
	var f := FileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE)
	f.store_string(JSON.stringify(result.objects, "", true, true))
	f.close()
	grove.free()
	var bad = script.new()
	bad.species_file = "res://missing.tree.ron"
	exporter.addon_object(bad, Transform3D.IDENTITY, "bad")
	bad.free()
	quit(0 if result.controllers.is_empty() and exporter.errors.size() == 1 and "missing.tree.ron" in exporter.errors[0] else 1)
