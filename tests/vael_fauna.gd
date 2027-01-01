extends SceneTree
## Same actors and inputs in the installed VaelGo runtime and the export
## overlay. The reference path does not use C3D, export_agent or its tables.
const World := preload("res://addons/godot_fauna/world.gd")
const Site := preload("res://addons/godot_fauna/site.gd")
const COUNT := 900
const PLACES := [["Food",[-4.,2.],.7],["Water",[5.,1.],.5],
	["Bush",[1.,-6.],.4],["Burrow",[-8.,-5.],.2],["Cover",[4.,4.],1.]]
const POSITIONS := [[-3,2],[-2,4],[2,1],[1,-2],[-4,-2],[3,3],[-3,3],[5,-3],[0,1],[5,1]]


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var write_scene := args.size()>1
	var world := World.new()
	var scene := Node3D.new()
	scene.name = "Fauna"
	scene.set_meta("c3d_exclude_autoloads",["VaelDebug","Game"])
	var cam := Camera3D.new()
	cam.position = Vector3(0,8,15)
	cam.rotation.x = -.47
	cam.fov = 43
	scene.add_child(cam,true)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color("bcc9d4")
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color("aed2e4")
	scene.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-.9,-.5,.1)
	scene.add_child(sun)
	var ground := MeshInstance3D.new()
	var box := PlaneMesh.new()
	box.size = Vector2(30,30)
	box.subdivide_width = 1
	box.subdivide_depth = 1
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color("87af56")
	box.material = mat
	ground.mesh = box
	scene.add_child(ground,true)
	var catalog = JSON.parse_string(FileAccess.get_file_as_string("res://data/content/wildlife.json"))
	var bodies := []
	var definitions := []
	for index in catalog.species.size():
		var row: Dictionary = catalog.species[index]
		var site := Site.new()
		site.kind = "Range"
		site.name = row.id
		site.species = row.id
		site.count = 2 if row.id in ["hare","wolf"] else 1
		site.half_size = Vector2(8,8)
		site.seed_value = 71+29*index
		site.position = Vector3(POSITIONS[index][0],0.,POSITIONS[index][1])
		site.set_meta("c3d_faces",325)
		var needs := {"Hunger":98.,"Thirst":20.} if row.id in ["fox","wolf","hare","boar"] else {"Thirst":98.}
		site.set_meta("c3d_needs",needs)
		scene.add_child(site,true)
		if write_scene:
			continue
		var info := world.load_brain("res://data/content/"+str(row.brain),row.diet)
		var names: Array = info.brain.choose.options.duplicate()
		var other: Array = info.activities.keys()
		other.sort()
		for activity in other:
			if not names.has(activity):
				names.append(activity)
		var nodes: Array = info.brain.threat.reactions.keys()
		nodes.sort()
		for seat in site.count:
			var pos := [site.position.x+seat*.5,site.position.z]
			var id := world.spawn(site.species,Vector2(pos[0],pos[1]),{
				"seed":site.seed_value+seat,"seat":seat,"group":index+1,"home":World.plane(site.position),
				"radius":site.half_size.length(),"needs":needs})
			bodies.append([id,pos,false,false])
			definitions.append([names,nodes])
	for p in PLACES:
		var marker := Site.new()
		marker.kind = p[0]
		marker.position = Vector3(p[1][0],0.,p[1][1])
		marker.radius = p[2]
		scene.add_child(marker,true)
	var output := FileAccess.open(args[0],FileAccess.WRITE)
	if write_scene:
		var exporter = load(args[1]+"/examples/godot/addons/c3d/exporter.gd").new()
		var data: Dictionary = exporter.extract(scene)
		if not exporter.errors.is_empty():
			printerr(exporter.errors)
			scene.free()
			quit(1)
			return
		output.store_string(JSON.stringify(data,"",true,true))
	else:
		world.features(PLACES)
		var previous := Vector2(75,75)
		for tick in COUNT:
			var player := Vector2(75,75)
			if tick>=90 and tick<260:
				player = Vector2(4.,4.)
			if tick>=260 and tick<410:
				player = Vector2(4.-(tick-260)*.1,2.)
			var speed := previous.distance_to(player)/(1./30.)
			previous = player
			output.store_float(player.x)
			output.store_float(player.y)
			# Re-feed identical transforms to isolate differences in the
			# decision layer from collision, quantization and steering.
			var rows := world.step(1./30.,{"bodies":bodies,"players":[[[player.x,player.y],speed]],"seconds_per_hour":60.})
			for i in rows.size():
				var row: Dictionary = rows[i]
				var def: Array = definitions[i]
				var reaction: int = def[1].find(row.anim)+1 if row.activity=="react" else 0
				var activity: int = def[0].find(row.activity)
				var target: Array = row.target if row.target is Array else [0.,0.]
				for v in [bodies[i][1][0],bodies[i][1][1],activity,reaction,row.health,row.speed,row.fear,
						row.hunger,row.thirst,row.fatigue,int(row.target!=null),target[0],target[1]]:
					output.store_float(v)
				if args[0].ends_with("travel.bin") and row.target is Array:
					var at := Vector2(bodies[i][1][0],bodies[i][1][1])
					var next := at.move_toward(Vector2(target[0],target[1]),float(row.speed)/30.)
					bodies[i][1] = [next.x,next.y]
	output.close()
	scene.free()
	quit()
