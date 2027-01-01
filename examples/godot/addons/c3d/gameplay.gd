@tool
extends RefCounted
## Lower optional gameplay resources on the detached scene. Keep all third-party
## dependencies dynamic so a plain C3D project can still load this script.
const PC := "res://addons/phantom_camera/scripts/"
const HOST := PC + "phantom_camera_host/phantom_camera_host.gd"
const LENS := PC + "phantom_camera/phantom_camera_3d.gd"
const NOISE := PC + "phantom_camera/phantom_camera_noise_emitter_3d.gd"
const RIG := "res://game/hero/camera_rig.gd"
const ICONS := "res://addons/controller_icons/"
const AUTO := {
	"PhantomCameraManager": PC + "managers/phantom_camera_manager.gd",
	"DialogueManager": "res://addons/dialogue_manager/dialogue_manager.gd",
	"ControllerIcons": ICONS + "ControllerIcons.gd",
}
var data := {}
var cameras := {}
var lenses := []
var hosts := []
var frames := {}
var books := {}


static func script_path(object: Object) -> String:
	var script = object.get_script() if object else null
	return script.resource_path if script else ""


static func icon_source(node: Node) -> Object:
	if not (node is TextureRect or node is Button):
		return null
	if script_path(node) in [ICONS+"objects/TextureRect.gd", ICONS+"objects/Button.gd"]:
		return node
	var texture: Texture2D = node.texture if node is TextureRect else node.icon
	return texture if script_path(texture) == ICONS+"objects/ControllerIconTexture.gd" else null


# Choose the native backend before routing a mixed scene through Bullet.
static func uses_addon(node: Node) -> bool:
	if node.has_meta("c3d_dialogue") or node.get_meta("c3d_hero", false):
		return true
	if node.get_class() in ["LimboHSM", "BTState", "LimboState", "BTPlayer"] or icon_source(node):
		return true
	var script := script_path(node)
	if script in [HOST, LENS, NOISE] or (script == "res://game/things/pickup.gd" and node.has_meta("c3d_receiver")):
		return true
	if (node is Camera3D or node is WorldEnvironment) and node.compositor:
		for effect in node.compositor.compositor_effects:
			if script_path(effect) == "res://addons/post_effect_stack/effect_stack_runner.gd":
				return true
	return false


static func transform(node: Node3D) -> Transform3D:
	var value := node.transform
	while not node.top_level and node.get_parent() is Node3D:
		node = node.get_parent()
		value = node.transform * value
	return value


func collect(r, node: Node, world: Transform3D, path: String) -> bool:
	if node is MeshInstance3D and node.get_meta("c3d_hero",false):
		if data.has("hero"):
			r.errors.append(path + ": use um único c3d_hero")
		data.hero = {"path":path,"floor":world.origin.y,"mask":node.get_meta("c3d_mask",1),"hp":node.get_meta("c3d_hp",100.),"damage":node.get_meta("c3d_damage",20.),
			"stance":node.get_meta("c3d_stance",38.),"reach":node.get_meta("c3d_reach",2.3),
			"speed":node.get_meta("c3d_speed",4.5)}
	if node.has_meta("c3d_dialogue"):
		var source = node.get_meta("c3d_dialogue")
		var book := dialogue(r, source, path)
		if not book.is_empty():
			if not data.has("talk"):
				data.talk = []
			data.talk.append({"path":path, "book":book, "cue":node.get_meta("c3d_cue","start"),
				"events":node.get_meta("c3d_events",{}),
				"state":node.get_meta("c3d_state",{}), "radius":node.get_meta("c3d_range",4.)})
	if node is Camera3D:
		cameras[node] = path
	if (node is Camera3D or node is WorldEnvironment) and node.compositor:
		grade(r, node.compositor, path)
	var script := script_path(node)
	if script == "res://game/things/pickup.gd" and node.has_meta("c3d_receiver"):
		var target = node.get_node_or_null(node.get_meta("c3d_receiver"))
		var root := node
		for i in path.count("/"):
			root = root.get_parent()
		if not target or not (target == root or root.is_ancestor_of(target)) or not node.item.is_valid_identifier() or not node.inscription.is_empty():
			r.errors.append(path + ": informe um receptor de coleta e um item sem inscrição")
			return true
		if not data.has("pickups"):
			data.pickups = []
		data.pickups.append({"path":path, "receiver":str(root.name) if target == root else str(root.name)+"/"+str(root.get_path_to(target)),
			"item":node.item, "amount":node.amount, "xp":node.xp, "heal":node.healing,
			"radius":node.get_meta("c3d_range",3.2), "budget":node.get_meta("c3d_faces",96)})
		return true
	if script == HOST:
		hosts.append(node)
		return true
	if script == LENS:
		lenses.append(node)
		return true
	if script == NOISE:
		if node.noise:
			data.impulse = [node.noise.frequency, node.decay_time]
		return true
	if script == RIG and node.has_node("Orbit") and script_path(node.get_node("Orbit")) == LENS:
		frames[node] = node.explore
		return true
	var icon_resource := icon_source(node)
	if icon_resource:
		if node.visible:
			icon(r, node, icon_resource, path)
		return true
	if node.get_class() in ["LimboHSM","BTState","LimboState"]:
		r.errors.append(path + ": máquina de estados LimboAI sem conversor")
		return true
	if node.get_class() == "BTPlayer":
		if not node.behavior_tree:
			r.errors.append(path + ": BTPlayer sem BehaviorTree")
			return true
		var tree := task(r, node.behavior_tree.root_task, path)
		if not data.has("players"):
			data.players = []
		var owner := node.get_parent()
		var entry := {"path":path.get_base_dir(), "tree":tree, "role":owner.get_meta("c3d_role",""),
			"state":owner.get_meta("c3d_state",{})}
		if node.behavior_tree.resource_path == "res://game/town/greeting.tres":
			entry.book = dialogue(r,"res://game/dialogues/ambient/town.dialogue",path)
		data.players.append(entry)
		return true
	return false


func grade(r, compositor: Compositor, path: String) -> void:
	for runner in compositor.compositor_effects:
		if not runner or not runner.enabled or script_path(runner) != "res://addons/post_effect_stack/effect_stack_runner.gd":
			continue
		if not runner.stack_resource:
			continue
		for effect in runner.stack_resource.get_enabled_effects():
			if script_path(effect) != "res://game/graphics/post/valley.gd":
				r.errors.append(path + ": Post Effect Stack sem conversor para " + script_path(effect))
				continue
			var constants: PackedFloat32Array = effect._build_push_constant(Vector2i(1024,600),0)
			var values := Array(constants.slice(2,6))
			if data.has("grade") and data.grade != values:
				r.errors.append(path + ": use uma gradação de cores por cena")
			data.grade = values


func dialogue(r, source: Variant, path: String) -> String:
	var key := str(source.resource_path if source is Resource else source)
	if books.has(key):
		return key
	var compiler := "res://addons/dialogue_manager/compiler/compiler.gd"
	if source is Resource and "cues" in source and "lines" in source:
		books[key] = {"cues":source.cues, "lines":source.lines}
	elif key.begins_with("res://") and key.ends_with(".dialogue") and FileAccess.file_exists(key) and ResourceLoader.exists(compiler):
		var result = load(compiler).compile_string(FileAccess.get_file_as_string(key),key)
		if result.errors.is_empty():
			books[key] = {"cues":result.cues, "lines":result.lines}
	if not books.has(key):
		r.errors.append(path + ": falha ao compilar o diálogo " + key)
		return ""
	return key


func icon(r, node: Control, source, path: String) -> void:
	var tree := Engine.get_main_loop() as SceneTree
	var manager = tree.root.get_node_or_null("ControllerIcons")
	var local: bool = manager == null
	if local:
		manager = load(AUTO.ControllerIcons).new()
		manager._settings = load(ICONS+"settings.tres")
		if manager._settings.custom_mapper:
			manager.Mapper = manager._settings.custom_mapper.new()
	var rect: Rect2 = r.presentation.rects.get(node.get_parent(),Rect2(0,0,1024,600))
	var start := rect.position + rect.size * Vector2(node.anchor_left,node.anchor_top) + Vector2(node.offset_left,node.offset_top)
	var width := clampi(roundi(minf(node.size.x,node.size.y)),8,64)
	var item := {"path":path, "x":roundi(start.x), "y":roundi(start.y), "images":[]}
	var style: int = source.force_controller_icon_style if "force_controller_icon_style" in source else -1
	var mode: int = source.show_only if "show_only" in source else source.show_mode
	for device in 2:
		var forced: int = source.force_type
		var image: Texture2D = manager.parse_path(source.path, device if not forced else forced-1, -1, style)
		if not image or (mode and mode != device+1):
			item.images.append("")
			continue
		var pixels := image.get_image()
		if pixels.is_compressed():
			pixels.decompress()
		pixels.resize(width,width,Image.INTERPOLATE_LANCZOS)
		item.images.append(Marshalls.raw_to_base64(pixels.save_png_to_buffer()))
	if local:
		manager.free()
	if item.images == ["",""]:
		r.errors.append(path + ": ControllerIcons sem imagem para " + str(source.path))
	if not data.has("icons"):
		data.icons = []
	data.icons.append(item)


func task(r, root, path: String) -> Dictionary:
	if not root:
		r.errors.append(path + ": tarefa ausente")
		return {}
	var kind: String = root.get_class()
	var out := {"type":kind, "children":[]}
	var script := script_path(root)
	if script == "res://game/town/tasks/nearby.gd":
		out.merge({"distance":root.distance,"height":root.height})
	elif script == "res://game/town/tasks/greet.gd":
		out.merge({"roles":Array(root.roles),"when":root.when,"cue":root.cue,
			"min":root.min_seconds,"max":root.max_seconds,"banter":root.use_banter})
	elif script == "res://game/town/tasks/face.gd":
		out.merge({"hero":root.face_hero,"speed":root.turn_speed})
	elif kind == "BTSubtree" and root.subtree:
		return task(r, root.subtree.root_task, path)
	elif not script.is_empty() or kind not in ["BTSequence","BTSelector","BTAlwaysSucceed","BTDynamicSelector"]:
		r.errors.append(path + ": tarefa LimboAI sem conversor " + kind + " " + script)
	if script:
		out.type = script.get_file().get_basename()
	for i in root.get_child_count():
		var child = root.get_child(i)
		if child.is_enabled():
			out.children.append(task(r, child, path))
	return out


func finish(r) -> void:
	if data.has("hero"):
		for obj in r.objects:
			if obj.path == data.hero.path:
				obj.gameplay = true
	for item in data.get("pickups", []):
		var pieces := []
		for obj in r.objects:
			if obj.path.begins_with(item.path + "/"):
				obj.gameplay = true
				obj.face_target = clampi(int(item.budget),12,2048)
				pieces.append(obj.path)
		if pieces.size() != 1:
			r.errors.append(item.path + ": o item deve ter uma única malha")
		else:
			item.path = pieces[0]
	for item in data.get("players", []) + data.get("talk", []):
		for obj in r.objects:
			if obj.path == item.path or obj.path.get_base_dir() == item.path:
				obj.gameplay = true
	if not books.is_empty():
		data.books = books
	for host in hosts:
		var camera = host.get_parent()
		if not cameras.has(camera):
			r.errors.append("PhantomCameraHost sem Camera3D")
			continue
		var active = null
		var conversation = null
		for lens in lenses:
			if not lens.visible or not (lens.host_layers & host.host_layers):
				continue
			if lens.name == &"Conversation" and lens.get_parent() == host.get_parent().get_parent():
				conversation = lens
			if not active or lens.priority > active.priority:
				active = lens
		if not active:
			continue
		var pose := transform(active)
		var framing: Vector4 = frames.get(active.get_parent(), Vector4.ZERO)
		var pivot := Vector3.ZERO
		if active.follow_target and active.follow_mode:
			if active.follow_mode not in [1,2,6]:
				r.errors.append(cameras[camera] + ": modo de seguimento Phantom Camera sem suporte")
				continue
			pivot = transform(active.follow_target).origin + active.follow_offset
			if framing != Vector4.ZERO:
				pivot = transform(active.get_parent()).origin + Vector3.UP * framing.z + pose.basis.x * framing.y
			pose.origin = pivot
			if active.follow_mode == 6:
				pose.origin += pose.basis.z.normalized() * (framing.x if framing.x else active.follow_distance)
		if active.look_at_mode == 2 and active.look_at_target:
			var target: Vector3 = transform(active.look_at_target).origin + active.look_at_offset
			if not target.is_equal_approx(pose.origin):
				pose = pose.looking_at(target)
		for c in r.cameras:
			if c.path != cameras[camera]:
				continue
			c.eye = r._xyz(pose.origin)
			c.forward = r._xyz(-pose.basis.z.normalized())
			c.fov = active.camera_3d_resource.fov if active.camera_3d_resource else camera.fov
			if active.follow_mode == 6:
				c.pivot = r._xyz(pivot)
			c.phantom = {"priority":active.priority,"mode":active.follow_mode,
				"duration":active.tween_resource.duration if active.tween_resource else 0.}
			if active.has_meta("c3d_deadzone"):
				var margin: Variant = active.get_meta("c3d_deadzone")
				if typeof(margin) not in [TYPE_FLOAT, TYPE_INT] or not is_finite(margin) or margin < 0:
					r.errors.append(c.path + ": c3d_deadzone exige uma margem em metros")
				else:
					c.phantom.deadzone = margin
			if conversation and conversation.camera_3d_resource:
				c.phantom.conversation = {"fov":conversation.camera_3d_resource.fov,
					"offset":r._xyz(conversation.look_at_offset),
					"duration":conversation.tween_resource.duration if conversation.tween_resource else 0.}
