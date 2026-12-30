extends SceneTree
## godot --headless -s addons/c3d_fixed/convert_animation.gd -- SOURCE RIG CLIP OUTPUT.tres [PROFILE.json|-] [FPS] [loop|once]
const Transfer = preload("retarget.gd")


func _initialize() -> void:
	run.call_deferred()


func run() -> void:
	var args := OS.get_cmdline_user_args()
	if not convert_clip(args):
		push_error("Expected SOURCE RIG.tscn CLIP OUTPUT.tres [PROFILE.json|-] [FPS] [loop|once]. Use SOURCE --list for names.")
		quit(1)
		return
	quit()


func convert_clip(args: PackedStringArray) -> bool:
	var listing := args.size()==2 and args[1]=="--list"
	if not listing and (args.size()<4 or args.size()>7 or not args[3].ends_with(".tres")):
		return false
	var source := Transfer.read_scene(args[0])
	if not source:
		return false
	root.add_child(source)
	var players := source.find_children("*","AnimationPlayer")
	var rig := Transfer.skeleton(source)
	if not rig or players.size()!=1:
		return false
	var player := players[0] as AnimationPlayer
	if listing:
		for name in player.get_animation_list():
			print(name," ",player.get_animation(name).length," s")
		return true
	var actor := Transfer.read_scene(args[1])
	if not actor:
		return false
	root.add_child(actor)
	var target := Transfer.skeleton(actor)
	if not target or target.get_parent()!=actor or target.name!=&"Esqueleto":
		return false
	var config: Dictionary = target.get_meta("c3d_profile",{})
	if args.size()>4 and args[4]!="-":
		config = Transfer.profile(args[4])
		if config.is_empty():
			return false
	var fps := 15
	if args.size()>5:
		if not args[5].is_valid_int():
			return false
		fps = int(args[5])
	if args.size()>6 and args[6] not in ["loop","once"]:
		return false
	var loop := args[6]=="loop" if args.size()>6 else args[2].ends_with("_Loop")
	var clip := Transfer.bake(rig,player,target,config,args[2],fps,loop)
	if not clip or ResourceSaver.save(clip,args[3])!=OK:
		return false
	print("OK: ",args[2]," → ",args[3]," (",target.get_bone_count()," bones, ",fps," fps)")
	return true
