@tool
extends RefCounted
## Offline only. Transfer absolute orientations before reconstructing the
## target hierarchy. This also folds omitted spine and clavicle joints.
const FRONT_X := Basis(Vector3(0,0,-1), Vector3.UP, Vector3.RIGHT)
const HUMANOID := ["pelvis","thigh_r","calf_r","foot_r","thigh_l","calf_l","foot_l",
	"spine_01","spine_03","upperarm_r","lowerarm_r","hand_r","upperarm_l","lowerarm_l","hand_l","Head"]

static func read_scene(path: String) -> Node:
	if path.get_extension().to_lower()=="tscn":
		var packed := load(path) as PackedScene
		return packed.instantiate() if packed else null
	var bytes: PackedByteArray
	if path.get_extension().to_lower()=="zip":
		var zip := ZIPReader.new()
		if zip.open(path)!=OK:
			return null
		if zip.file_exists("Unreal-Godot/UAL2.glb"):
			bytes = zip.read_file("Unreal-Godot/UAL2.glb")
		zip.close()
	elif path.get_extension().to_lower()=="glb":
		bytes = FileAccess.get_file_as_bytes(path)
	var doc := GLTFDocument.new()
	var data := GLTFState.new()
	if bytes.is_empty() or doc.append_from_buffer(bytes,"",data)!=OK:
		return null
	var scene := doc.generate_scene(data)
	if scene and Engine.is_editor_hint():
		# GLTFDocument uses intermediate mesh nodes inside the editor.
		for part: ImporterMeshInstance3D in scene.find_children("*","ImporterMeshInstance3D"):
			var body := MeshInstance3D.new()
			body.mesh = part.mesh.get_mesh() if part.mesh else null
			body.skin = part.skin
			body.skeleton = part.skeleton_path
			body.transform = part.transform
			part.replace_by(body)
			body.name = part.name
			body.owner = scene
			part.free()
	return scene


static func skeleton(scene: Node) -> Skeleton3D:
	var rigs := scene.find_children("*","Skeleton3D")
	return rigs[0] if rigs.size()==1 else null


static func profile(path: String) -> Dictionary:
	var result: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not result is Dictionary or not result.get("bones") is Dictionary or not result.get("down",[]) is Array:
		return {}
	var mapping: Dictionary = result.bones
	if mapping.is_empty() or mapping.size()>24 or result.get("forward","+Z") not in ["+X","+Z"]:
		return {}
	for key: String in mapping:
		if key.is_empty() or key.validate_node_name()!=key or not mapping[key] is String or mapping[key].is_empty():
			return {}
	for key in result.get("down",[]):
		if not key is String or key not in mapping:
			return {}
	return result


static func axes(config: Dictionary) -> Basis:
	return Basis.IDENTITY if config.get("forward","+Z")=="+X" else FRONT_X


static func prepare(source: Skeleton3D, target: Skeleton3D, config: Dictionary) -> Dictionary:
	if not source.global_transform.is_equal_approx(Transform3D.IDENTITY):
		push_error("Apply the source skeleton transform before retargeting")
		return {}
	var count := target.get_bone_count()
	var map: Dictionary = config.get("bones",{})
	var ids: Array[int] = []
	var corrections: Array[Basis] = []
	var axis := axes(config)
	if count<1 or count>24 or (not map.is_empty() and map.size()!=count):
		return {}
	for b in count:
		var name := target.get_bone_name(b)
		var id := source.find_bone(map.get(name,name if map.is_empty() else ""))
		var parent := target.get_bone_parent(b)
		if id<0 or id in ids or parent>=b or (parent<0)!=(b==0) or not target.get_bone_rest(b).basis.is_equal_approx(Basis.IDENTITY):
			push_error("Incompatible mapping or rest at "+str(name))
			return {}
		ids.append(id)
		var rest := source.get_bone_global_rest(id).basis.orthonormalized()
		var correction := (axis*rest).transposed()
		if name in config.get("down",[]):
			correction *= Basis(Quaternion(Vector3.DOWN,axis*rest.y))
		corrections.append(correction)
	return {"ids":ids,"corrections":corrections,"axis":axis}


static func sample(source: Skeleton3D, binding: Dictionary) -> Dictionary:
	var rotations: Array[Basis] = []
	var ids: Array = binding.ids
	for i in ids.size():
		var pose := source.get_bone_global_pose(ids[i])
		var basis: Basis = binding.axis*pose.basis*binding.corrections[i]
		rotations.append(basis.orthonormalized())
	var delta := source.get_bone_global_pose(ids[0]).origin-source.get_bone_global_rest(ids[0]).origin
	return {"rotation":rotations,"delta":binding.axis*delta}


static func new_clip(rig: Skeleton3D, fps: int, steps: int, loop: bool) -> Animation:
	var clip := Animation.new()
	clip.length = float(steps)/fps
	clip.loop_mode = Animation.LOOP_LINEAR if loop else Animation.LOOP_NONE
	clip.step = 1.0/fps
	for i in range(-1,rig.get_bone_count()):
		var track := clip.add_track(Animation.TYPE_POSITION_3D if i<0 else Animation.TYPE_ROTATION_3D)
		clip.track_set_path(track,NodePath(str(rig.name)+":"+rig.get_bone_name(maxi(i,0))))
	return clip


static func key(clip: Animation, rig: Skeleton3D, pose: Dictionary, time: float) -> void:
	clip.position_track_insert_key(0,time,rig.get_bone_rest(0).origin+pose.delta)
	for b in rig.get_bone_count():
		var parent := rig.get_bone_parent(b)
		var base: Basis = pose.rotation[b]
		if parent>=0:
			base = pose.rotation[parent].transposed()*base
		clip.rotation_track_insert_key(b+1,time,base.get_rotation_quaternion())


static func bake(source: Skeleton3D, player: AnimationPlayer, target: Skeleton3D,
		config: Dictionary, name: String, fps: int, loop: bool) -> Animation:
	var binding := prepare(source,target,config)
	if binding.is_empty() or not player.has_animation(name) or fps<1 or fps>60:
		return null
	var duration := player.get_animation(name).length
	var steps := maxi(2 if loop else 1,roundi(duration*fps))
	if steps+int(not loop)>3601:
		return null
	var clip := new_clip(target,fps,steps,loop)
	player.stop()
	source.reset_bone_poses()
	player.play(name)
	for i in steps+int(not loop):
		player.seek(duration*i/steps,true,true)
		var pose := sample(source,binding)
		if not pose.delta.is_finite():
			return null
		var displacement: Vector3 = pose.delta.abs()
		if displacement[displacement.max_axis_index()]*2048>=32767.5:
			push_error("Root translation exceeds C3D range. Use an in-place clip.")
			return null
		key(clip,target,pose,float(i)/fps)
	return clip
