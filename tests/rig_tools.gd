extends SceneTree
## Round-trip through the same exporter as a fixed-camera project.
const Author = preload("res://addons/c3d_fixed/author.gd")


func _initialize() -> void:
	check.call_deferred()


func check() -> void:
	var actor := load("res://rig.tscn").instantiate() as Node3D
	root.add_child(actor)
	var rig := actor.get_node("Esqueleto") as Skeleton3D
	var player := actor.get_node("AnimationPlayer") as AnimationPlayer
	var clip := load("res://run.tres") as Animation
	var once := load("res://dash.tres") as Animation
	assert(clip.loop_mode==Animation.LOOP_LINEAR and once.loop_mode==Animation.LOOP_NONE)
	assert(is_equal_approx(once.track_get_key_time(0,once.track_get_key_count(0)-1),once.length))
	assert(clip.get_track_count()==rig.get_bone_count()+1)
	var library := player.get_animation_library("")
	assert(library.add_animation("run",clip)==OK)
	assert(library.add_animation("dash",once)==OK)
	player.play("run")
	player.seek(0,true,true)
	var foot := rig.find_bone("foot_r")
	var start := rig.get_bone_global_pose(foot).origin
	player.seek(clip.length/2,true,true)
	assert(start.distance_to(rig.get_bone_global_pose(foot).origin)>0.1)
	var author := Author.new()
	var data := author.actor(actor)
	assert(author.errors.is_empty(),str(author.errors))
	var file := FileAccess.open("res://actor.json",FileAccess.WRITE)
	file.store_string(JSON.stringify(data))
	file.close()
	quit()
