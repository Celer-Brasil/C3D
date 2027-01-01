@tool
extends RefCounted
## Export only. No call to play(), seek(), physics or scene lifecycle.
const Builder := preload("rig_builder.gd")
const SkinExport := preload("skin.gd")
const SCRIPT := "res://addons/godot_puppet/puppet.gd"
const TUNING := "res://game/core/puppets.gd"


static func sibling(mesh: MeshInstance3D) -> Node:
	var sk := mesh.get_parent() as Skeleton3D
	if sk and mesh.skin and mesh.has_meta("c3d_faces") and not mesh.get_meta("c3d_rest_pose",false):
		for child in sk.get_children():
			if child.get_script() and child.get_script().resource_path == SCRIPT and child.visible:
				return child
	return null


static func inspect(n: Node, sk: Skeleton3D) -> Dictionary:
	var kernel = ClassDB.instantiate("PuppetKernel")
	var desc: Dictionary = n._description(sk)
	desc.id = "actor"
	var poses := [Transform3D.IDENTITY]
	for i in sk.get_bone_count():
		poses.append(sk.get_bone_pose(i))
	var mount: Dictionary = kernel.dispatch(desc,poses)
	if not mount.get("mounted",false):
		return {"error":mount.get("error","rig inválido")}
	var result: Dictionary = kernel.dispatch({"op":"step","delta":1./30., "gravity":[0,-9.81,0],
		"actors":[{"id":"actor","commands":[],"observe":true}]}, poses, PackedFloat32Array())
	var frame: Dictionary = result.get("actors",{}).get("actor",{})
	if not frame.has("rig") or frame.rig.parts.size() != 16 or mount.bones.size() != 16:
		return {"error":"PuppetKernel não retornou os 16 corpos"}
	var mass := 0.
	var inertia := 0.
	var parts := []
	for part in frame.rig.parts:
		var p := Vector3(part.pos[0],part.pos[1],part.pos[2])
		mass += part.mass
		inertia += part.mass*p.length_squared()
		parts.append({"mass":part.mass,"pos":part.pos,"parent":part.parent,
			"limits":part.joint.slice(2) if part.joint else []})
	return {"kind":"puppet","mass":mass,"inertia":inertia,"parts":parts,
		"source":mount.bones,"settings":desc.config}


static func creature(r, mesh: MeshInstance3D, world: Transform3D, obj: Dictionary, kind: String, size: float, rites: Array) -> void:
	var sk := mesh.get_parent() as Skeleton3D
	if not sk or not ResourceLoader.exists(SCRIPT) or not ResourceLoader.exists(TUNING):
		return
	var puppet = load(SCRIPT).new()
	puppet.profile = load(TUNING).tuning(kind,size)
	var motion := inspect(puppet,sk)
	puppet.free()
	if motion.has("error"):
		r._warn(obj.path+": "+str(motion.error)+". Usando a pose de repouso.")
		return
	motion.spells = []
	for rite in rites:
		motion.spells.append(rite.clip)
	bind(r,mesh,world,obj,motion,"enemy")


## Keep the main articulation of each limb. The skin reducer maps omitted
## bones to their closest retained ancestor, just like a humanoid rig.
static func animal(r, mesh: MeshInstance3D, world: Transform3D, obj: Dictionary, clips: Dictionary) -> void:
	var sk := mesh.get_parent() as Skeleton3D
	if not sk:
		r.errors.append(obj.path+": modelo de fauna sem Skeleton3D")
		return
	var keep := ["Hips","Spine","Spine2","Neck","Head","Tail1","LeftArm","LeftForeArm",
		"RightArm","RightForeArm","LeftUpLeg","LeftLeg","RightUpLeg","RightLeg","LeftHindFoot","RightHindFoot"]
	if sk.find_bone("pelvis")>=0:
		keep = ["pelvis","spine_01","spine_02","neck_01","Head","upperarm_l","lowerarm_l",
			"upperarm_r","lowerarm_r","thigh_l","calf_l","thigh_r","calf_r"]
	elif sk.find_bone("Body")>=0:
		keep = ["Body","Claw.L.0","Claw.R.0","Tail.0","Tail.3","Tail.6"]
		for side in ["L","R"]:
			for leg in 4:
				for part in 2:
					keep.append("Leg.%s.%d.%d" % [side,leg,part])
	var source := []
	for name in keep:
		var id := sk.find_bone(name)
		if id>=0:
			source.append(id)
	bind(r,mesh,world,obj,{"source":source,"parts":[],"clips":clips},"fauna")
	if obj.get("clips",[]).size()!=3:
		r.errors.append(obj.path+": faltam clipes de repouso, caminhada ou corrida no modelo de fauna")


static func bind(r, mesh: MeshInstance3D, world: Transform3D, obj: Dictionary, motion: Dictionary, role: String) -> void:
	var sk := mesh.get_parent() as Skeleton3D
	var skin := mesh.skin
	if not sk or not skin or mesh.get_node_or_null(mesh.skeleton)!=sk or not mesh.transform.is_equal_approx(Transform3D.IDENTITY):
		r.errors.append(obj.path+": centralize a malha com Skin sob o Skeleton3D do Puppet")
		return
	var axis := SkinExport.AXES * world.basis
	var scale := axis.get_scale()
	if not scale.is_equal_approx(Vector3.ONE*scale.x) or axis.determinant()<=0:
		r.errors.append(obj.path+": Puppet requer escala uniforme positiva")
		return
	var names := {}
	for id in motion.source:
		var name := str(sk.get_bone_name(id))
		names[name] = name
	var dst := Skeleton3D.new()
	var builder := Builder.new()
	var remap := builder.hierarchy(sk,dst,{"bones":names,"forward":"+X"})
	if remap.is_empty():
		dst.free()
		r.errors.append(obj.path+": "+builder.error)
		return
	var bones := []
	var ids: Array[int] = []
	for i in dst.get_bone_count():
		var name := dst.get_bone_name(i)
		var id := sk.find_bone(name)
		var origin := axis * sk.get_bone_global_rest(id).origin
		var delta := axis * dst.get_bone_rest(i).origin
		ids.append(id)
		bones.append({"name":str(name),"parent":dst.get_bone_parent(i),
			"offset":[delta.x,delta.y,delta.z],"pivot":[origin.x,origin.y,origin.z]})
	dst.free()
	var binds: Array[int] = []
	var basis: Array[Transform3D] = []
	for i in skin.get_bind_count():
		var id := skin.get_bind_bone(i)
		if skin.get_bind_name(i)!=&"":
			id = sk.find_bone(skin.get_bind_name(i))
		if id<0 or id>=remap.size():
			r.errors.append(obj.path+": vínculo de Skin inválido")
			return
		binds.append(remap[id])
		basis.append(sk.get_bone_global_rest(id)*skin.get_bind_pose(i))
	for k in obj.surfaces.size():
		var s: Dictionary = obj.surfaces[k]
		var data := mesh.mesh.surface_get_arrays(k)
		var vertices: PackedVector3Array = data[Mesh.ARRAY_VERTEX]
		if not data[Mesh.ARRAY_BONES] or not data[Mesh.ARRAY_WEIGHTS] or vertices.is_empty():
			r.errors.append(obj.path+": pesos ausentes na malha do Puppet")
			return
		var stride := int(data[Mesh.ARRAY_WEIGHTS].size()/float(vertices.size()))
		if stride not in [4,8] or data[Mesh.ARRAY_BONES].size()!=stride*vertices.size() or data[Mesh.ARRAY_WEIGHTS].size()!=stride*vertices.size():
			r.errors.append(obj.path+": use quatro ou oito pesos por vértice")
			return
		var joints := PackedInt32Array()
		for i in vertices.size():
			var index := builder.influence(data,i,stride,binds)
			if index<0:
				r.errors.append(obj.path+": peso sem ancestral no Puppet")
				return
			var point := Vector3.ZERO
			for j in range(i*stride,(i+1)*stride):
				var weight: float = data[Mesh.ARRAY_WEIGHTS][j]
				if weight>0:
					point += (basis[data[Mesh.ARRAY_BONES][j]]*vertices[i])*weight
			point = axis*point
			s.points[i] = [point.x,point.y,point.z]
			joints.append(index)
		s.joints = joints
	for i in motion.parts.size():
		motion.parts[i].slot = remap[motion.source[i]]
	motion.role = role
	# Character front (+Z) in the exported mesh's XY plane.
	var forward := (axis*Vector3.BACK).normalized()
	motion.forward = [forward.x, forward.y]
	motion.erase("source")
	obj.bones = bones
	obj.motion = motion
	obj.clips = []
	var wanted := ["idle","run","attack","hit"] if role in ["hero","enemy"] else ["idle","talk"]
	if role=="hero":
		wanted.append_array(["swordblock","roll","jump","crouchidle","swordheavy"])
	var node: Node = sk
	while node:
		for child in node.get_children():
			if child is AnimationPlayer:
				if role=="fauna":
					for gait in ["idle","walk","run"]:
						var key := str(motion.clips.get(gait,""))
						if not child.has_animation(key):
							key = "Animator3D_"+key
						if child.has_animation(key):
							var data := sample(sk,child,key,axis,ids,bones,gait)
							if not data.is_empty():
								obj.clips.append(data)
					return
				var spells := []
				for options in motion.get("spells",[]):
					var chosen := ""
					for key in options.split(","):
						if child.has_animation(key):
							chosen=key
							if not wanted.has(key):
								wanted.append(key)
							break
					spells.append(chosen)
				for label in wanted:
					if child.has_animation(label):
						var clip := sample(sk,child,label,axis,ids,bones)
						if not clip.is_empty():
							obj.clips.append(clip)
				if not obj.clips.is_empty():
					motion.spells = spells
					return
		node = node.get_parent()


static func sample(sk: Skeleton3D, player: AnimationPlayer, label: String, axis: Basis, ids: Array[int], bones: Array, gait := "") -> Dictionary:
	var root := player.get_node_or_null(player.root_node)
	var clip := player.get_animation(label)
	if not root or clip.length<=0 or clip.length>60:
		return {}
	var rotations := {}
	var positions := {}
	for i in clip.get_track_count():
		var path := clip.track_get_path(i)
		if not clip.track_is_enabled(i) or not clip.track_get_key_count(i) or root.get_node_or_null(NodePath(path.get_concatenated_names()))!=sk:
			continue
		var id := sk.find_bone(path.get_concatenated_subnames())
		if id<0:
			continue
		match clip.track_get_type(i):
			Animation.TYPE_ROTATION_3D: rotations[id]=i
			Animation.TYPE_POSITION_3D: positions[id]=i
	if rotations.is_empty():
		return {}
	var loop := label in ["idle","run","talk","crouchidle"]
	var fps := 4 if label in ["idle","crouchidle"] else (10 if label=="talk" else 15)
	var frames := maxi(2,roundi(clip.length*fps))
	if gait!="":
		loop = true
		frames = 4 if gait=="idle" else 7
		fps = maxi(1,roundi(frames/clip.length))
		label = gait
	var samples := []
	var order: Array[int] = []
	for id in ids:
		var chain: Array[int] = []
		while id>=0 and not order.has(id):
			chain.push_front(id)
			id=sk.get_bone_parent(id)
		order.append_array(chain)
	var correction := {}
	for i in ids:
		correction[i]=(axis*sk.get_bone_global_rest(i).basis).inverse()
	for frame in frames+int(not loop):
		var time := clip.length*frame/frames
		var poses := {}
		for id in order:
			var local := sk.get_bone_rest(id)
			if rotations.has(id):
				local.basis = Basis(clip.rotation_track_interpolate(rotations[id],time).normalized())
			if positions.has(id):
				local.origin = clip.position_track_interpolate(positions[id],time)
			var parent := sk.get_bone_parent(id)
			poses[id] = poses[parent]*local if parent>=0 else local
		var delta: Vector3 = axis*(poses[ids[0]].origin-sk.get_bone_global_rest(ids[0]).origin)
		# Ground motion comes from the controller, even during a roll.
		if gait!="" or label in ["run","roll","jump"]:
			delta.x=0
			delta.y=0
		var row := [delta.x,delta.y,delta.z]
		var absolute: Array[Basis] = []
		for i in ids.size():
			var id := ids[i]
			var orientation: Basis = (axis*poses[id].basis*correction[id]).orthonormalized()
			absolute.append(orientation)
			var parent: int = bones[i].parent
			if parent>=0:
				orientation = absolute[parent].transposed()*orientation
			var angles := orientation.get_euler(EULER_ORDER_ZYX)*(180./PI)
			row.append_array([angles.x,angles.y,angles.z])
		samples.append(row)
	return {"name":label,"samples":samples,"fps":fps,"loop":loop,"seconds":clip.length}
