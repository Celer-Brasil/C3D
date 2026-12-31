extends SceneTree

# Extrai a cena com o addon instalado e imprime o JSON que o build.py recebe.
func _initialize() -> void:
	var Exporter := load("res://addons/c3d/exporter.gd")
	var scene := (load(OS.get_environment("C3D_SCENE")) as PackedScene).instantiate()
	var exporter = Exporter.new()
	var data: Dictionary = exporter.extract(scene)
	scene.free()
	data["warnings"] = Array(exporter.warnings)
	data["errors"] = Array(exporter.errors)
	data["clear"] = Exporter._clear_color()
	data["viewport"] = Exporter._viewport()
	print("EXTRACT ", JSON.stringify(data))
	quit()
