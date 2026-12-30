extends SceneTree
# Use Godot's own analyzer. Only the build machine needs GDNC.
func _initialize() -> void:
	var compiler: Object = Engine.get_singleton("GDNCCompiler")
	if not compiler:
		quit(1)
		return
	var args := OS.get_cmdline_user_args()
	var scripts := {}
	for i in range(1, args.size()):
		var ir: String = compiler.dump_ir(args[i])
		if ir.is_empty():
			push_error("Sem IR para " + args[i])
			quit(1)
			return
		scripts[args[i]] = ir
	var out := FileAccess.open(args[0], FileAccess.WRITE)
	if not out:
		quit(1)
		return
	out.store_string(JSON.stringify(scripts))
	out.close()
	quit()
