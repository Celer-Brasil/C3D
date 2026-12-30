extends RefCounted
# Lower a BlendTree to a postorder list. Store local poses relative to
# the bind axes already baked into the C3D vertices by skin.gd.
var errors: Array[String] = []
var tree: AnimationTree
var graph: AnimationNodeBlendTree
var player: AnimationPlayer
var skin
var links := {}
var ops := []
var params := {}
var rig_path: NodePath

func bake(name: String) -> Dictionary:
	if not player.has_animation(name):
		errors.append("animação ausente " + name)
		return {}
	var clip := player.get_animation(name)
	var rig: Skeleton3D = skin.rig
	var tracks := {}
	for k in clip.get_track_count():
		if not clip.track_is_enabled(k):
			continue
		var path := clip.track_get_path(k)
		var kind := clip.track_get_type(k)
		if path.get_concatenated_names() != rig_path.get_concatenated_names() or path.get_subname_count() != 1 or kind not in [Animation.TYPE_POSITION_3D, Animation.TYPE_ROTATION_3D, Animation.TYPE_SCALE_3D]:
			errors.append("trilha fora do esqueleto " + str(path))
			return {}
		var id := rig.find_bone(path.get_subname(0))
		if not tracks.has(id):
			tracks[id] = {}
		tracks[id][kind] = k
	if clip.loop_mode == Animation.LOOP_PINGPONG:
		errors.append("ping-pong em AnimationTree ainda sem suporte")
		return {}
	var count := maxi(2, roundi(clip.length * 15))
	var samples := []
	for f in count + 1:
		var time := f * clip.length / count
		var pose := []
		for j in skin.source_ids.size():
			var id: int = skin.source_ids[j]
			var parent: int = skin.bones[j].parent
			var axes: Basis = skin.axes if parent < 0 else skin.bases[parent]
			var rest := rig.get_bone_rest(id)
			var flags: Dictionary = tracks.get(id, {})
			var at := rest.origin
			var rot := rest.basis.get_rotation_quaternion()
			var size := 1.0
			if flags.has(Animation.TYPE_POSITION_3D):
				at = clip.position_track_interpolate(flags[Animation.TYPE_POSITION_3D],time)
			if flags.has(Animation.TYPE_ROTATION_3D):
				rot = clip.rotation_track_interpolate(flags[Animation.TYPE_ROTATION_3D],time)
			if flags.has(Animation.TYPE_SCALE_3D):
				var scale := clip.scale_track_interpolate(flags[Animation.TYPE_SCALE_3D],time)
				size = scale.x
				if size <= 0 or (scale-Vector3.ONE*size).length() > 0.001:
					errors.append(name + ": escala não uniforme em " + str(rig.get_bone_name(id)))
					return {}
			var q: Quaternion = (axes * Basis(rot.normalized()) * skin.bases[j].inverse()).orthonormalized().get_rotation_quaternion()
			var p := axes * at
			pose.append([q.x,q.y,q.z,q.w,p.x,p.y,p.z,size])
		samples.append(pose)
	return {"clip":name,"length":clip.length,"loop":clip.loop_mode == Animation.LOOP_LINEAR,"samples":samples}

func emit(key: StringName, speed: String, depth: int) -> int:
	if depth > 24 or not graph.has_node(key):
		errors.append("grafo inválido ou profundo demais")
		return -1
	var n := graph.get_node(key)
	var op: Dictionary
	if n is AnimationNodeAnimation:
		op = bake(n.animation)
		op.speed = speed
	elif n is AnimationNodeTimeScale:
		if not speed.is_empty():
			errors.append("TimeScale aninhado")
			return -1
		var field := "parameters/%s/scale" % key
		params[field] = tree.get(field)
		return emit(links.get([key,0],&""),field,depth+1)
	elif n is AnimationNodeBlend2:
		var field := "parameters/%s/blend_amount" % key
		params[field] = tree.get(field)
		var mask := 0
		for j in skin.source_ids.size():
			var path := NodePath(str(rig_path) + ":" + str(skin.bones[j].name))
			if not n.filter_enabled or n.is_path_filtered(path):
				mask |= 1 << j
		var left := emit(links.get([key,0],&""),speed,depth+1)
		var right := emit(links.get([key,1],&""),speed,depth+1)
		op = {"left":left,"right":right,"field":field,"mask":mask}
	else:
		errors.append("nó de AnimationTree sem suporte " + n.get_class())
		return -1
	ops.append(op)
	return ops.size()-1

func compile(n: AnimationTree, renderer, item: Dictionary) -> void:
	tree = n
	graph = tree.tree_root as AnimationNodeBlendTree
	player = tree.get_node_or_null(tree.anim_player) as AnimationPlayer
	if not graph or not player or not tree.active:
		errors.append("use AnimationTree ativo com BlendTree e AnimationPlayer")
		return
	var root := tree.get_node(tree.root_node)
	var mesh: MeshInstance3D
	for candidate in renderer.skins:
		if root.is_ancestor_of(candidate):
			if mesh:
				errors.append("use uma malha por AnimationTree")
				return
			mesh = candidate
	if not mesh:
		errors.append("AnimationTree requer malha com Skin anterior na árvore")
		return
	skin = renderer.skins[mesh]
	rig_path = root.get_path_to(skin.rig)
	var edges: Array = graph.get("node_connections")
	for i in range(0,edges.size(),3):
		links[[StringName(edges[i]),int(edges[i+1])]] = StringName(edges[i+2])
	emit(links.get([&"output",0],&""),"",0)
	var slot: int = renderer.meshes.find(mesh)
	if slot < 0:
		errors.append("malha da AnimationTree ausente")
		return
	renderer.objects[slot].bones = skin.bones
	item.tree_parameters = params
	item.rig = {"ops":ops,"slot":slot,"count":skin.bones.size(),"pivot":str(tree.get_path_to(skin.rig.get_parent()))}

# A directly controlled AnimationPlayer can share its library with discrete
# value/method clips. Keep the clock on the node so queue() and play()
# advance both sets of tracks together.
func compile_player(n: AnimationPlayer, renderer, item: Dictionary) -> Dictionary:
	player = n
	var root := n.get_node(n.root_node)
	var clips := {}
	for key in n.get_animation_list():
		if key == "RESET":
			continue
		var clip := n.get_animation(key)
		for j in clip.get_track_count():
			var path := clip.track_get_path(j)
			if not clip.track_is_enabled(j) or path.get_subname_count() != 1:
				continue
			var skeleton := root.get_node_or_null(NodePath(path.get_concatenated_names())) as Skeleton3D
			if not skeleton or skeleton.find_bone(path.get_subname(0)) < 0:
				continue
			if skin and skin.rig != skeleton:
				errors.append("use um esqueleto por AnimationPlayer")
				return clips
			if not skin:
				for mesh in renderer.skins:
					if renderer.skins[mesh].rig != skeleton:
						continue
					if skin:
						errors.append("use uma malha por AnimationPlayer")
						return clips
					skin = renderer.skins[mesh]
					var slot: int = renderer.meshes.find(mesh)
					if slot < 0:
						errors.append("malha ausente no AnimationPlayer")
						return clips
					renderer.objects[slot].bones = skin.bones
					rig_path = root.get_path_to(skeleton)
					item.rig = {"ops":ops,"slot":slot,"count":skin.bones.size(),"pivot":str(n.get_path_to(skeleton.get_parent())),"direct":true}
				if not skin:
					errors.append("AnimationPlayer sem malha com Skin")
					return clips
			var op := bake(key)
			op.speed = ""
			ops.append(op)
			clips[key] = true
			break
	return clips
