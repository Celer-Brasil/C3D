@tool
extends RefCounted
## Read the installed VaelGo scenes without starting their world, crowd or AI.
## Only serialized tasks and exposed tuning pass through this boundary.
const CREATURE := "res://game/creatures/creature.gd"
const TASKS := "res://game/ai/tasks/"
const COMPOSITES := ["BTSequence","BTSelector","BTDynamicSelector","BTAlwaysSucceed"]


static func branch(r, node, path: String) -> Dictionary:
	if not node or not node.is_enabled():
		r.errors.append(path + ": raiz LimboAI vazia ou inativa")
		return {}
	var kind: String = node.get_class()
	var out := {"type":kind, "children":[]}
	var script = node.get_script()
	if script:
		var source: String = script.resource_path
		if source.get_base_dir()+"/" != TASKS:
			r.errors.append(path + ": tarefa de combate desconhecida " + source)
			return {}
		out.type = source.get_file().get_basename()
		for prop in script.get_script_property_list():
			if prop.usage & PROPERTY_USAGE_EDITOR and prop.usage & PROPERTY_USAGE_STORAGE:
				out[prop.name] = node.get(prop.name)
	elif kind == "BTSubtree" and node.subtree:
		return branch(r,node.subtree.root_task,path)
	elif kind == "BTCheckVar" and node.value and node.value.value_source == 0:
		out.key = str(node.variable)
		out.op = node.check_type
		out.value = node.value.saved_value
	elif kind not in COMPOSITES:
		r.errors.append(path + ": nó LimboAI sem conversão " + kind)
		return {}
	for i in node.get_child_count():
		var child = node.get_child(i)
		if child.is_enabled():
			out.children.append(branch(r,child,path))
	return out


static func extract_ai(r, node, path: String) -> Dictionary:
	var machine = node.get_node_or_null("CreatureAI")
	var reaction = node.get_node_or_null("OnHit")
	if not machine or not reaction or machine.get_class() != "LimboHSM" or reaction.get_class() != "BTPlayer" or not machine.initial_state or not reaction.behavior_tree:
		r.errors.append(path + ": use o CreatureAI e o OnHit da cena do VaelGo")
		return {}
	if machine.update_mode != 2 or reaction.update_mode != 2:
		r.errors.append(path + ": CreatureAI e OnHit precisam usar atualização manual")
		return {}
	var states := {}
	for state in machine.get_children():
		if state.get_class() == "BTState" and state.behavior_tree:
			states[str(state.name)] = branch(r,state.behavior_tree.root_task,path+"/"+str(state.name))
		elif state.get_class() == "LimboState" and state.name == &"dead":
			states.dead = {}
		else:
			r.errors.append(path + ": estado desconhecido " + str(state.name))
	return {"initial":str(machine.initial_state.name), "states":states,
		"hit":branch(r,reaction.behavior_tree.root_task,path+"/OnHit")}


static func collect(r, node, world: Transform3D, path: String) -> void:
	var body = node.get_node_or_null("Body")
	var profile = body.profile if body and "profile" in body else null
	if not profile or not profile.has_method("record") or profile.id.is_empty():
		r.errors.append(path + ": Creature sem VaelEnemy no Body")
		return
	var data := extract_ai(r,node,path)
	if data.is_empty():
		return
	var stats: Dictionary = profile.record()
	var rites := []
	for rite in [profile.first_rite, profile.second_rite]:
		if rite:
			var props := {}
			for key in ["id","windup","reach","mult","cue","break_distance","hold_time","hint","cue_text","clip",
					"goal_radius","step_interval","step_margin","frost","venom"]:
				props[key] = rite.get(key)
			props.heal = rite.heal_fraction
			# Represent the editor's layout as local offsets plus a multiple of
			# the target distance. No Godot types remain in the packed data.
			var start: Dictionary = rite.layout(Vector2.ZERO, Vector2.ZERO, Vector2.DOWN)
			var end: Dictionary = rite.layout(Vector2.ZERO, Vector2.DOWN, Vector2.DOWN)
			for key in ["danger","goals"]:
				props[key] = []
				for i in start[key].size():
					var a: Vector3 = start[key][i]
					var b: Vector3 = end[key][i]
					props[key].append([a.x,a.y,b.y-a.y,a.z])
			rites.append(props)
	var asset: String = "res://assets/meshes/"+stats.model+"_lod0.glb"
	var packed := load(asset) as PackedScene
	if not packed:
		r.errors.append(path + ": modelo indisponível " + asset)
		return
	var root := packed.instantiate()
	var meshes := root.find_children("*","MeshInstance3D",true,false)
	if meshes.size() != 1 or not world.basis.is_equal_approx(Basis.IDENTITY):
		r.errors.append(path + ": use Creature sem rotação ou escala e modelo de uma malha")
		root.free()
		return
	var model := meshes[0] as MeshInstance3D
	var t := model.transform
	var parent := model.get_parent_node_3d()
	while parent:
		t = parent.transform * t
		parent = parent.get_parent_node_3d()
	t = Transform3D(Basis.IDENTITY.scaled(Vector3.ONE*stats.scale),Vector3.ZERO) * t
	model.set_meta("c3d_faces",node.get_meta("c3d_faces",420))
	model.set_meta("c3d_rest_pose",true)
	if node.has_meta("c3d_detail"):
		model.set_meta("c3d_detail",node.get_meta("c3d_detail"))
	var count: int = r.objects.size()
	r._mesh(model,world*t,path,Color.WHITE,true)
	if r.objects.size()>count:
		var obj: Dictionary = r.objects.pop_back()
		r.meshes.pop_back()
		r.transforms.pop_back()
		if node.get_meta("c3d_puppet",true):
			r.bridge.PuppetExport.creature(r,model,world*t,obj,profile.id,stats.scale,rites)
		obj.gameplay = true
		obj.addon = "limbo"
		r.procedural.append(obj)
		var game: Dictionary = r.gameplay.data
		if not game.has("enemies"):
			game.enemies = []
		data.merge({"path":path, "kind":profile.id, "stats":stats, "rites":rites,
			"leash":node.leash_factor, "index":node.get_index(),
			"wait":node.get_meta("c3d_wait",node.wait), "special_wait":node.get_meta("c3d_special_wait",node.special_wait),
			"rite_wait":node.get_meta("c3d_rite_wait",node.rite_wait),
			"night":node.get_meta("c3d_night",false)})
		game.enemies.append(data)
	root.free()
