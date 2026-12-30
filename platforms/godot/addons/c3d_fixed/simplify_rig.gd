extends SceneTree
## godot --headless -s addons/c3d_fixed/simplify_rig.gd -- SOURCE OUTPUT.tscn [PROFILE.json|-] [--fit]
const Transfer = preload("retarget.gd")


func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var args := OS.get_cmdline_user_args()
	var fit := args.size()>0 and args[-1]=="--fit"
	if fit:
		args.remove_at(args.size()-1)
	if args.size()<2 or args.size()>3 or not args[1].ends_with(".tscn") or args[0]==args[1] or not build(args,fit):
		push_error("Expected SOURCE OUTPUT.tscn [PROFILE.json|-] [--fit]. Check skeleton, skin and C3D limits.")
		quit(1)
		return
	quit()


func build(args: PackedStringArray, fit: bool) -> bool:
	var scene := Transfer.read_scene(args[0])
	if not scene:
		return false
	root.add_child(scene)
	var source := Transfer.skeleton(scene)
	if not source or not source.global_transform.is_equal_approx(Transform3D.IDENTITY):
		return false
	var cfg := {"bones":{}}
	if args.size()>2 and args[2]!="-":
		cfg = Transfer.profile(args[2])
		if cfg.is_empty():
			return false
	else:
		for bone in Transfer.HUMANOID:
			cfg.bones[bone] = bone
	var builder := preload("rig_builder.gd").new()
	var actor := builder.build(scene,cfg,fit)
	if not actor:
		push_error(("Over budget: " if builder.over_budget else "")+builder.error)
		return false
	root.add_child(actor)
	var packed := PackedScene.new()
	if packed.pack(actor)!=OK or ResourceSaver.save(packed,args[1])!=OK:
		return false
	print("OK: ",builder.report)
	return true
