extends SceneTree
## Run from the VaelGo project to resolve the real resources and their classes.
## No Game scene, saves, imports or dependency installations are needed.
func _initialize() -> void:
	run.call_deferred()


func mesh(parent: Node, label: String, p: Vector3, size: Vector3, color: Color) -> MeshInstance3D:
	var visual := MeshInstance3D.new()
	visual.name = label
	visual.position = p
	var cube := BoxMesh.new()
	cube.size = size
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	cube.material = mat
	visual.mesh = cube
	parent.add_child(visual)
	return visual


func model(parent: Node, label: String, file: String, at: Vector3, budget: int) -> MeshInstance3D:
	var source = load("res://assets/meshes/"+file+"_lod0.glb").instantiate()
	var original = source.find_children("*","MeshInstance3D",true,false)[0]
	var visual := MeshInstance3D.new()
	visual.name = label
	visual.mesh = original.mesh
	visual.transform = original.transform
	visual.position += at
	visual.set_meta("c3d_faces",budget)
	visual.set_meta("c3d_rest_pose",true)
	parent.add_child(visual)
	source.free()
	return visual


func run() -> void:
	var args := OS.get_cmdline_user_args()
	var exporter = load(args[0]+"/examples/godot/addons/c3d/exporter.gd").new()
	var scene := Node3D.new()
	var outside := args.size()>2
	var crossing := outside and args[2]=="crossing"
	scene.name = "Travessia" if crossing else ("Mata" if outside else "Vila")
	var rig = load("res://game/hero/camera_rig.tscn").instantiate()
	scene.add_child(rig)
	if crossing:
		rig.position.z = .9
		rig.explore = Vector4(5.05,-.2,.8,0)
		rig.get_node("Orbit").set_meta("c3d_deadzone",1.2)
		rig.get_node("Orbit").rotation.x = -.42
		# A short transition keeps the momentary focus on the speaker
		# responsive when returning to combat.
		var lens = rig.get_node("Conversation")
		lens.tween_resource = lens.tween_resource.duplicate()
		lens.tween_resource.duration = .30
		lens.look_at_offset.y = .68
	rig.get_node("Camera3D").compositor = load("res://game/graphics/post/valley.tres")
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color("a5abb2")
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color("aed2e4")
	scene.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-.9,-.5,.1)
	scene.add_child(sun)
	if not outside:
		mesh(scene,"Ground",Vector3(0,-.1,0),Vector3(18,.2,18),Color("839d53"))
	var npc: MeshInstance3D
	if outside:
		var source = load("res://assets/meshes/characters/npc_cook_lod0.glb").instantiate()
		npc = source.find_children("*","MeshInstance3D",true,false)[0]
		npc.name = "Merchant"
		npc.set_meta("c3d_faces",365 if crossing else 890)
		npc.get_parent().add_child(Puppet3D.new(),true)
		scene.add_child(source)
	else:
		npc = model(scene,"Merchant","characters/npc_cook",Vector3.ZERO,1050)
	npc.set_meta("c3d_dialogue","res://game/dialogues/house_a_cook.dialogue")
	npc.set_meta("c3d_role","merchant")
	if crossing:
		npc.set_meta("c3d_range",1.85)
	npc.set_meta("c3d_detail",npc.basis.inverse()*Vector3(0,1.42,.14))
	var listener := GDScript.new()
	listener.source_code = "extends MeshInstance3D\nvar visits: int = 0\nfunc on_start() -> void:\n\tvisits += 1\n"
	assert(listener.reload() == OK)
	npc.set_script(listener)
	npc.set_meta("c3d_events", {"tell:house_a_cook/start":"on_start"})
	npc.add_child(load("res://game/town/greeting.tscn").instantiate())
	if outside:
		woodland(scene, crossing)
		if crossing:
			var actors = load(args[0]+"/tests/vael_actors.gd")
			actors.hero(scene, Vector3(.3,0,1.6), 405)
			actors.enemy(scene, 0, "goblin", Vector3(-2,0,-.8), 315)
	else:
		model(scene,"Counter","interiors/tavern_bar", Vector3(0,0,.8),280)
		mesh(scene,"Wall",Vector3(0,2,-3.2),Vector3(12,4,.3),Color("ac8766"))
		for i in range(-2,3):
			mesh(scene,"Beam"+str(i),Vector3(i*2.6,2,-2.9),Vector3(.18,4,.2),Color("67432b"))
		mesh(scene,"Shelf",Vector3(0,1.85,-2.75),Vector3(12,.08,.36),Color("633729"))
		mesh(scene,"Shelf2",Vector3(0,1.1,-2.75),Vector3(12,.08,.36),Color("633729"))
		for side in [-1,1]:
			model(scene,"Books"+str(side),"interiors/bookshelf",Vector3(1.38*side,0,-1.96),250)
			model(scene,"Light"+str(side),"interiors/lantern_hanging",Vector3(1.05*side,1.99,-1.53),120)
	var icon := TextureRect.new()
	icon.position = Vector2(320,20) if crossing else Vector2(20,20)
	icon.size = Vector2(40,40)
	var tex = load("res://addons/controller_icons/objects/ControllerIconTexture.gd").new()
	tex.path = "ui_accept"
	icon.texture = tex
	scene.add_child(icon)
	# Exclude only the game bootstrap and debug server from this component test.
	scene.set_meta("c3d_exclude_autoloads", ["VaelDebug","Game"])
	var data: Dictionary = exporter.extract(scene)
	print("errors ",exporter.errors, " auto ",data.events.autoloads.size(), " components ",data.gameplay.keys())
	print("cameras ",data.cameras)
	var file := FileAccess.open(args[1],FileAccess.WRITE)
	file.store_string(JSON.stringify(data,"",true,true))
	file.close()
	scene.free()
	quit(0 if exporter.errors.is_empty() else 1)

func woodland(scene: Node3D, crossing: bool) -> void:
	var world = load("res://world.tscn").instantiate()
	for key in ["Grass","Terrain","Flora","Elements"]:
		var item = world.get_node(key)
		item.owner = null
		world.remove_child(item)
		scene.add_child(item)
		if key == "Terrain":
			item.set_meta("c3d_center", Vector3(-16,38.73,46))
		if key == "Flora":
			item.set_meta("c3d_limit", 6)
			if crossing:
				item.lod_distances.x = 5.
	world.free()
	var pack := Node.new()
	pack.name = "Bag"
	var inventory := GDScript.new()
	inventory.source_code = """extends Node
var potions: int = 0
func fits_potion(amount: int, xp: int, healing: float) -> bool:
	return potions + amount <= 3
func take_potion(amount: int, xp: int, healing: float) -> void:
	potions += amount
"""
	assert(inventory.reload() == OK)
	pack.set_script(inventory)
	scene.add_child(pack)
	var vial = load("res://game/world/objects/pickup.tscn").instantiate()
	vial.set_meta("c3d_receiver",NodePath("../Bag"))
	vial.position = Vector3(-.65,.15,.75)
	scene.add_child(vial)
	var rock = load("res://addons/godot_rocks/rock.gd").new()
	rock.position = Vector3(1.7,0,-1.8)
	scene.add_child(rock,true)
	var fence := Fence3D.new()
	fence.curve = Curve3D.new()
	fence.follow = "points"
	if crossing:
		fence.overrides = {"spacing": 3.5}
	fence.curve.add_point(Vector3(-4,0,-2))
	fence.curve.add_point(Vector3(3,0,-2))
	scene.add_child(fence,true)
	var stream := ShallowWater3D.new()
	stream.position = Vector3(-4,-.17,-1.)
	stream.set_meta("c3d_width",2.8)
	var flow := PackedVector3Array()
	for i in 81:
		# Steady inflow, a local depth change and an open downstream edge.
		flow.append(Vector3(.24 if i%9 < 3 else .18,.42,0.))
	stream.set_meta("c3d_water_state",flow)
	stream.set_meta("c3d_fixed_edges",true)
	scene.add_child(stream,true)
	var site = load("res://addons/godot_fauna/site.gd").new()
	site.kind = "Range"
	site.species = "hare"
	site.count = 2
	site.half_size = Vector2(.65,.4)
	site.position = Vector3(1.4,0,-.48)
	site.set_meta("c3d_faces",128 if crossing else 196)
	scene.add_child(site,true)
