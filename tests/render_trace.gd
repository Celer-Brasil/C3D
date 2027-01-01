extends SceneTree

# Extract the fixed-step renderer fixture independently of the game export.
func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var exporter = load("res://addons/c3d/exporter.gd").new()
	var monitor = exporter.ErrorMonitor.new()
	OS.add_logger(monitor)
	var scene = load(args[0]) as PackedScene
	var root = scene.instantiate() if scene else null
	OS.remove_logger(monitor)
	if not root or monitor.failed:
		if root:
			root.free()
		push_error("Execute godot --headless --import no projeto.")
		quit(1)
		return
	var levels = exporter._levels(root)
	if not exporter.errors.is_empty():
		push_error("\n".join(exporter.errors))
		quit(1)
	else:
		var out := FileAccess.open(args[1], FileAccess.WRITE)
		out.store_string(JSON.stringify({"name": str(root.name), "levels": levels}, "", true, true))
		out.close()
		quit()
	root.free()
