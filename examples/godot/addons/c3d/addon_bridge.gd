@tool
extends RefCounted
## Optional addons. Never preload their scripts in the exporter.
const ElementsExport := preload("elements.gd")
const PuppetExport := preload("puppet.gd")
const TERRAIN := "res://terrain/terrain.gd"
const RIVER := "res://terrain/shallows.gd"
const TYPES := {
	RIVER: "fluid",
	TERRAIN: "terrain",
	"res://addons/godot_flora/forest.gd": "forest",
	"res://flora/vael_flora.gd": "forest",
	"res://grass/vael_grass.gd": "grass",
	"res://addons/godot_rocks/rock.gd": "rocks",
	"res://addons/godot_fence/fence.gd": "fence",
	"res://addons/godot_elements/elements.gd": "elements",
	"res://addons/godot_grass/grass.gd": "grass",
	"res://addons/godot_fluid/shallows.gd": "fluid",
	"res://addons/godot_fluid/domain.gd": "fluid",
	"res://addons/godot_fauna/site.gd": "fauna",
	"res://addons/godot_puppet/puppet.gd": "puppet",
}
var field
var anchor := Vector3.ZERO
var walking := false
var climate: Dictionary
var habitat := []
var fauna_profiles: Array[Dictionary] = []
var rigs: Array[Dictionary] = []
# APP1 can insert generated props and release proxy meshes before finish().
# Keep references only to the authored skinned siblings of each Puppet.
var rig_meshes: Dictionary = {}


func accepts(n: Node3D) -> bool:
	if n.has_method("_c3d_export"):
		return true
	var script := n.get_script() as GDScript
	if not script or not TYPES.has(script.resource_path):
		return false
	if script.resource_path == RIVER:
		return ResourceLoader.exists("res://addons/godot_fluid/shallows.gd")
	if script.resource_path == TERRAIN:
		return n.has_meta("c3d_center") and ResourceLoader.exists("res://terrain/source.gd")
	if script.resource_path.begins_with("res://addons/"):
		return true
	var base := script.get_base_script()
	return base != null and TYPES.get(base.resource_path) == TYPES[script.resource_path]


static func vector(a: Array) -> Vector3:
	return Vector3(a[0], a[1], a[2])


static func surface(color: Color, double := false) -> Dictionary:
	return {"points": [], "indices": [], "double": double, "glow": false,
		"color": color.clamp().to_rgba32() >> 8}


static func add_mesh(r, obj: Dictionary, mesh: Mesh, t: Transform3D, colors: Array) -> void:
	for i in mesh.get_surface_count():
		var a := mesh.surface_get_arrays(i)
		var s := surface(colors[i % colors.size()])
		for v: Vector3 in a[Mesh.ARRAY_VERTEX]:
			s.points.append(r._xyz(t * v))
		var idx: PackedInt32Array = a[Mesh.ARRAY_INDEX] if a[Mesh.ARRAY_INDEX] != null else PackedInt32Array(range(s.points.size()))
		for j in range(0, idx.size(), 3):
			s.indices.append_array([idx[j], idx[j+2], idx[j+1]])
		obj.surfaces.append(s)


func collect(r, n, world: Transform3D, path: String) -> Array:
	if n.has_method("_c3d_export"):
		var tree: Dictionary = r.addon_object(n, world, path)
		return [] if tree.is_empty() else [tree]
	if not world.is_finite() or world.basis.determinant() <= 0.000001:
		r.errors.append(path + ": transformação de addon inválida")
		return []
	var kind: String = TYPES[n.get_script().resource_path]
	var obj := {"path": path, "at": r._xyz(world.origin), "surfaces": [], "addon": kind}
	var t := Transform3D(world.basis, Vector3.ZERO)
	match kind:
		"terrain":
			if field:
				ground(r, obj, t)
		"forest":
			return forest(r, n, obj, world)
		"rocks":
			var mesh: Mesh = n.generate_mesh()
			if not mesh or not mesh.get_surface_count():
				r.errors.append(path + ": Rock3D sem geometria")
				return []
			var colors := []
			for i in mesh.get_surface_count():
				var mat := mesh.surface_get_material(i)
				var tint: Variant = mat.get_shader_parameter("tint") if mat is ShaderMaterial else null
				colors.append(tint if tint is Color else Color("867969"))
			add_mesh(r, obj, mesh, t, colors)
			if n.solid:
				r.physics.walls.append({"bounds": world * mesh.get_aabb(), "layer": 1})
		"fence":
			if not n.curve or n.curve.point_count < 2 or not n.has_method("build_data"):
				r.errors.append(path + ": atualize godot-fence e forneça ao menos dois pontos")
				return []
			var saved: Callable = n.ground
			if field and n.follow == "terrain" and not saved.is_valid():
				n.ground = _fence_height
			var data: Dictionary = n.build_data(world)
			n.ground = saved
			if data.has("error"):
				r.errors.append(path + ": " + data.error)
				return []
			if data.pivot != null and n.get_meta("c3d_interactive",walking):
				return _gate(r, n, world, obj, data)
			var gate := Transform3D.IDENTITY
			if data.pivot != null:
				var pivot := vector(data.pivot)
				gate.basis = Basis(Vector3.UP, -deg_to_rad(n.open_degrees))
				gate.origin = pivot - gate.basis * pivot
			for part in ["fixed", "moving"]:
				if not data[part]:
					continue
				_fence_part(r, obj, data, part, t * gate if part == "moving" else t)
			for i in data.boxes.size():
				var box: Array = data.boxes[i]
				var at := Transform3D(Basis(Vector3.UP, box[1]), vector(box[0]))
				if n.collider == "segment" and i == data.boxes.size()-1:
					at = gate * at
				var size := vector(box[2])
				r.physics.walls.append({"bounds": world * at * AABB(-size * .5, size), "layer": n.collision_layer, "terrain":n.follow == "terrain"})
		"elements":
			if not climate.is_empty():
				r.errors.append(path + ": use apenas um Elements3D")
				return []
			climate = ElementsExport.sample_day(r,n,path)
			return []
		"grass":
			grass(r, n, obj, t)
		"fluid":
			if n.get_script().resource_path == RIVER:
				river(r, n, obj, world)
			else:
				water(r, n, obj, t)
		"fauna":
			return fauna(r, n, obj, t)
		"puppet":
			puppet(r, n, path)
			return []
	return [] if obj.surfaces.is_empty() else [obj]


func _fence_height(x: float, z: float) -> float:
	return field.ground_below(Vector3(anchor.x+x,4096.,anchor.z+z))-anchor.y


func _fence_part(r, obj: Dictionary, data: Dictionary, part: String, pose: Transform3D) -> void:
	var colors := []
	for slot in data[part + "_slots"]:
		colors.append([Color("915934"), Color("b1905f"), Color("555961")][int(slot)])
	add_mesh(r, obj, data[part], pose, colors)


# The moving mesh is authored in the fence frame. Rebase only its vertices
# onto the hinge. The interaction stays at the middle of the original span.
func _gate(r, n, world: Transform3D, obj: Dictionary, data: Dictionary) -> Array:
	if not data.moving or not data.fixed or data.posts.size() < 2 or not world.basis.y.normalized().is_equal_approx(Vector3.UP):
		r.errors.append(obj.path + ": o portão requer folha, dois pilares e eixo vertical")
		return []
	var pivot := vector(data.pivot)
	var center := world * ((vector(data.posts[0]) + vector(data.posts[1])) * .5)
	var motion := {"kind":"gate", "degrees":n.open_degrees, "center":r._xyz(center),
		"reach":n.get_meta("c3d_range",3.)}
	var leaf := {"path":obj.path+"/Leaf","at":r._xyz(world*pivot),"surfaces":[],
		"addon":"fence", "motion":motion}
	_fence_part(r, obj, data, "fixed", Transform3D(world.basis,Vector3.ZERO))
	_fence_part(r, leaf, data, "moving", Transform3D(world.basis,-(world.basis*pivot)))
	for i in data.boxes.size():
		var box: Array = data.boxes[i]
		var pose := Transform3D(Basis(Vector3.UP,box[1]),vector(box[0]))
		var half := vector(box[2])*.5
		if n.collider == "segment" and i==data.boxes.size()-1:
			var basis := world.basis * pose.basis
			motion.box = {"center":r._xyz(world.basis*(pose.origin-pivot)),
				"x":r._xyz(basis.x*half.x), "z":r._xyz(basis.z*half.z), "layer":n.collision_layer}
		else:
			r.physics.walls.append({"bounds": world * pose * AABB(-half,half*2.),
				"layer":n.collision_layer, "terrain":n.follow=="terrain"})
	return [obj,leaf]


func finish(r) -> void:
	if not climate.is_empty():
		ElementsExport.attach(r,climate)
	# Features may appear after a Range in the scene tree.
	for profile in fauna_profiles:
		profile.sites = habitat
	for rig in rigs:
		var found := false
		for obj in r.objects:
			if obj.path.get_base_dir() != rig.parent:
				continue
			var source: Dictionary = rig_meshes.get(obj.path,{})
			if source.get("puppet",0) == rig.id:
				var role := "hero" if source.mesh.get_meta("c3d_hero",false) else "actor"
				PuppetExport.bind(r,source.mesh,source.world,obj,rig.motion.duplicate(true),role)
			else:
				obj.motion = {"kind":"puppet","mass":rig.motion.mass,"inertia":rig.motion.inertia}
			found = true
		if not found:
			r.errors.append(rig.parent + ": Puppet3D requer uma malha irmã no Skeleton3D")


# Resolve before visiting siblings. The editor-only World Tools and
# VaelLandscape save strokes on the terrain and masks on the grass map.
func prepare(r, root: Node) -> void:
	for node in [root] + root.find_children("*", "Node3D", true, false):
		if node is MeshInstance3D and node.get_meta("c3d_hero",false) and node.visible:
			walking = true
		if not node is Node3D or not node.has_meta("c3d_center") or not node.visible:
			continue
		var script := node.get_script() as GDScript
		if not script or script.resource_path != TERRAIN or not accepts(node):
			continue
		if field:
			r.errors.append("Use um recorte de VaelTerrain por cena")
			return
		anchor = node.get_meta("c3d_center")
		field = load("res://terrain/source.gd").load_field()
		if not field or not field.set_strokes(node.strokes):
			r.errors.append("VaelTerrain: não foi possível aplicar os traços do editor")
			field = null
			return


func ground(r, obj: Dictionary, t: Transform3D) -> void:
	var soil := surface(Color("80964e"))
	soil.face_colors = []
	for z in range(-8,9):
		for x in range(-8,9):
			var y: float = field.height(anchor.x+x*1.75, anchor.z+z*1.75)-anchor.y
			if not is_finite(y) or absf(y) >= 16.:
				r.errors.append(obj.path + ": aproxime c3d_center da altura do terreno")
				return
			soil.points.append(r._xyz(t * Vector3(x*1.75, y, z*1.75)))
	for i in 272:
		if i%17 == 16:
			continue
		soil.indices.append_array([i,i+17,i+1, i+1,i+17,i+18])
		var slope := absf(soil.points[i][2]-soil.points[i+18][2])
		var color := Color("819952").lerp(Color("826f54"),clampf(slope*.7,0.,1.))
		soil.face_colors.append(color.to_rgba32()>>8)
		soil.face_colors.append(color.to_rgba32()>>8)
	obj.surfaces.append(soil)
	if t.basis.y.normalized().is_equal_approx(Vector3.UP):
		var inv := t.basis.inverse()
		obj.grid = {"x":[inv.x.x/1.75,inv.z.x/1.75], "z":[inv.x.z/1.75,inv.z.z/1.75]}


func grass(r, n, obj: Dictionary, t: Transform3D) -> void:
	if not t.basis.y.normalized().is_equal_approx(Vector3.UP):
		r.errors.append(obj.path + ": o vento requer um campo horizontal")
		return
	if not n.enabled or n.density <= 0:
		return
	if n.get_script().resource_path == "res://grass/vael_grass.gd":
		var data: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://data/grass.json"))
		if not data is Dictionary or not data.has_all(["styles","side","plots","cell"]):
			r.errors.append(obj.path + ": mapa de grama ausente ou inválido")
			return
		n.style_map = data
		n.mask = FileAccess.get_file_as_bytes("res://data/grass.rg8")
	if not n._configure():
		r.errors.append(obj.path + ": preset de grama inválido")
		return
	var heights := PackedFloat32Array()
	heights.resize(225)
	var center: Vector3 = n.get_meta("c3d_center", anchor)
	var origin := Vector2i(roundi(center.x)-6, roundi(center.z)-6)
	if field and n.get_script().resource_path == "res://grass/vael_grass.gd":
		n.sampler.field = field
		heights = n.sampler.read(origin-Vector2i.ONE,15)
		for i in heights.size():
			heights[i] -= center.y
	var tiles: Array = n.scatter.tile(origin, heights, n.density, n.seed, .1)
	var styles: Array = n.Inspector.apply(n.source_styles, n.palette_edits)
	var plants := []
	for style in styles:
		plants.append_array(style.plants)
	for group in 2:
		var buf: PackedFloat32Array = tiles[group]
		var count := buf.size() / 16
		var limit := mini(count, 24 if group else 104)
		if limit == 0:
			continue
		var s := surface(Color.WHITE, true)
		s.face_colors = []
		for i in limit:
			var j := int(i * count / limit) * 16
			var at := Vector3(buf[j+3]-6, buf[j+7], buf[j+11]-6)
			var w := Vector3(buf[j],0,buf[j+8]).normalized() * .085
			for v in [at-w, at+w, at + Vector3.UP * buf[j+5]]:
				s.points.append(r._xyz(t * v))
				s.indices.append(s.indices.size())
			var plant: Dictionary = plants[clampi(int(buf[j+12]), 0, plants.size()-1)]
			var c: Vector3 = vector(plant.head_color if group else plant.tip_color) * n.tint
			s.face_colors.append(Color(c.x,c.y,c.z).linear_to_srgb().clamp().to_rgba32() >> 8)
		obj.surfaces.append(s)
	var wind: Vector3 = t.basis * Vector3(n.wind.x, 0, n.wind.y) * n.wind_scale
	var local_weather: bool = n.get_script().resource_path=="res://grass/vael_grass.gd"
	if not is_finite(n.recovery) or n.recovery <= 0:
		r.errors.append(obj.path + ": recuperação da relva inválida")
		return
	obj.motion = {"kind":"grass", "wind":r._xyz(wind.limit_length(1.)),
		"tracks":{"step":n.tracks.STEP, "recovery":n.recovery, "vael":local_weather}}
	if local_weather:
		obj.motion.climate = n.wind_scale


# VaelGo creates its patch in _process. Sample the same bed and upstream
# reservoir at export time without adding nodes to the author's scene.
func river(r, n, obj: Dictionary, world: Transform3D) -> void:
	if not field or not world.is_equal_approx(Transform3D.IDENTITY):
		r.errors.append(obj.path + ": Shallows requer VaelTerrain com c3d_center e transformação identidade")
		return
	var width := float(n.get_meta("c3d_width",9.))
	if not (.5 <= width and width <= 16.):
		r.errors.append(obj.path + ": largura de rio inválida")
		return
	var patch = load("res://addons/godot_fluid/shallows.gd").new()
	var bed := PackedFloat32Array()
	var values := PackedVector3Array()
	var wet := 0
	var corner := Vector3(-width*.5,0.,-width*.5)
	for z in 9:
		for x in 9:
			var p := anchor + corner + Vector3(x+.5,0,z+.5)*(width/9.)
			var hit: Dictionary = field.surface(p.x,p.z)
			var flow: Vector2 = hit.get("flow",Vector2.ZERO)
			var h := float(hit.get("depth",0.))
			wet += int(h>.001)
			bed.append(hit.get("ground",1000.)-anchor.y)
			values.append(Vector3(h,flow.x,flow.y))
	if wet:
		obj.at = r._xyz(corner)
		patch.paused = not n.simulate
		patch.set_meta("c3d_width",width)
		patch.set_meta("c3d_fixed_edges",true)
		patch.set_meta("c3d_bed",bed)
		patch.set_meta("c3d_water_state",values)
		water(r,patch,obj,Transform3D.IDENTITY)
	patch.free()


func water(r, n, obj: Dictionary, t: Transform3D) -> void:
	if not t.basis.y.is_equal_approx(Vector3.UP) or not t.basis.is_equal_approx(t.basis.orthonormalized()):
		r.errors.append(obj.path + ": água requer Y vertical e escala unitária")
		return
	var width := float(n.get_meta("c3d_width", n.side * n.cell_size if "side" in n else 4.))
	var depth := float(n.get_meta("c3d_depth", 0.))
	var dynamic: bool = n.has_meta("c3d_water_state")
	if not dynamic and depth == 0.:
		r._warn(obj.path + ": domínio vazio. Configure c3d_water_state ou c3d_depth.")
		return
	if not (.5 <= width and width <= 16.) or (not dynamic and not (.001 < depth and depth <= 8.)):
		r.errors.append(obj.path + ": profundidade ou largura de água inválida")
		return
	var bed := PackedFloat32Array()
	bed.resize(81)
	var initial := bed.duplicate()
	var grid = ClassDB.instantiate("ShallowGrid")
	if dynamic:
		var values = n.get_meta("c3d_water_state")
		var floor_data = n.get_meta("c3d_bed",bed)
		if not (values is PackedVector3Array and floor_data is PackedFloat32Array and values.size()==81 and floor_data.size()==81):
			r.errors.append(obj.path + ": c3d_water_state e c3d_bed requerem 9 × 9 valores")
			return
		bed = floor_data
		var cells := []
		for i in 81:
			var v: Vector3 = values[i]
			if not v.is_finite() or not (.001 < v.x and v.x <= 8.) or not absf(bed[i]) <= 6.:
				r.errors.append(obj.path + ": use uma área submersa de 9 × 9 células")
				return
			if not n.paused and maxf(absf(v.y),absf(v.z))+sqrt(9.81*v.x) > 4.*.22*(width/9.)*30.:
				r.errors.append(obj.path + ": aumente c3d_width para respeitar quatro subpassos de água")
				return
			initial[i] = v.x
			cells.append([v.x,v.y,v.z])
		if not grid.configure(9,width/9.,bed,initial) or not grid.set_reservoir(values):
			r.errors.append(obj.path + ": ShallowGrid recusou o estado da água")
			return
		if not n.paused:
			obj.motion = {"kind":"water","width":width,"cells":cells,"bed":Array(bed),
				"fixed":bool(n.get_meta("c3d_fixed_edges",false)), "axis":r._xyz(t.basis.x),
				"header":ProjectSettings.globalize_path("res://addons/godot_fluid/shallow_step.h")}
	else:
		initial.fill(depth)
		if not grid.configure(9, width / 9., bed, initial):
			r.errors.append(obj.path + ": ShallowGrid recusou o domínio")
			return
		if not n.paused:
			obj.motion = {"kind":"water", "depth":depth, "width":width}
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, grid.surface())
	add_mesh(r, obj, mesh, t, [Color("409ab3")])


func fauna(r, n, obj: Dictionary, t: Transform3D) -> Array:
	if n.kind != "Range":
		habitat.append({"kind":n.kind,"at":[-obj.at[1],-obj.at[0]],"radius":n.radius})
		return []
	var catalog := "res://data/content/wildlife.json"
	var row := {}
	if FileAccess.file_exists(catalog):
		var data = JSON.parse_string(FileAccess.get_file_as_string(catalog))
		if data is Dictionary:
			for entry in data.get("species",[]):
				if entry.id == n.species:
					row = entry
					break
	var brain := "res://kernel/assets/%s.noetic.ron" % n.species if row.is_empty() else "res://data/content/"+str(row.brain)
	brain = str(n.get_meta("c3d_brain",brain))
	var mesh: Mesh = n.get_meta("c3d_mesh") if n.has_meta("c3d_mesh") else null
	var model: Node
	if not mesh and row.has("model"):
		var path := "res://assets/meshes/%s_lod0.glb" % row.model
		if ResourceLoader.exists(path):
			model = load(path).instantiate()
			var shapes: Array = model.find_children("*","MeshInstance3D",true,false)
			if shapes.size() == 1:
				mesh = shapes[0].mesh
				t = t.scaled_local(Vector3.ONE*float(row.get("scale",1.)))
	if not mesh or not FileAccess.file_exists(brain):
		if model: model.free()
		r.errors.append(obj.path + ": Range requer uma espécie do catálogo ou c3d_mesh e c3d_brain")
		return []
	var world = load("res://addons/godot_fauna/world.gd").new()
	var info: Dictionary = world.load_brain(brain,row.get("diet",{}))
	if info.get("species") != n.species:
		if model: model.free()
		r.errors.append(obj.path + ": espécie e cérebro Noetic incompatíveis")
		return []
	var reduce: bool = n.has_meta("c3d_faces") or not row.is_empty()
	if reduce:
		var proxy := MeshInstance3D.new()
		proxy.mesh = mesh
		proxy.set_meta("c3d_faces",n.get_meta("c3d_faces",128))
		proxy.set_meta("c3d_rest_pose",true)
		if n.has_meta("c3d_detail"):
			proxy.set_meta("c3d_detail",n.get_meta("c3d_detail"))
		var before: int = r.objects.size()
		r._mesh(proxy,t,obj.path,Color.WHITE,true)
		proxy.free()
		if r.objects.size() == before:
			if model: model.free()
			return []
		var item: Dictionary = r.objects.pop_back()
		r.meshes.pop_back()
		r.transforms.pop_back()
		obj.surfaces = item.surfaces
		if model:
			var shape = model.find_children("*","MeshInstance3D",true,false)[0]
			PuppetExport.animal(r,shape,t,obj,row.clips)
			model.free()
		obj.face_target = item.face_target
		if item.has("detail"):
			obj.detail = item.detail
	else:
		add_mesh(r, obj, mesh, t, [n.get_meta("c3d_color",Color("996341"))])
	var body := {}
	if obj.has("clips"):
		var path := "res://game/creatures/motion.tres"
		var motion = load(path) if ResourceLoader.exists(path) else ClassDB.instantiate("FaunaMotion")
		body = {"rates":row.get("anim_rate",[1.4,1.7]),"radius":row.body_radius,
			"ease":1.-exp(-motion.acceleration/30.),"turn":1.-exp(-motion.turn_speed/30.),
			"reach":motion.separation_radius,"strength":motion.separation_strength,"limit":motion.separation_limit}
	var objects := []
	var rng := RandomNumberGenerator.new()
	rng.seed = n.seed_value
	if n.count > 8:
		r._warn(obj.path + ": limite de 8 animais por território")
	for i in mini(8, n.count):
		var actor := obj.duplicate()
		actor.path += "/%d" % i
		if i:
			actor.surfaces = []
			actor.fauna_source = objects[0].path
		actor.at = [obj.at[0]+rng.randf_range(-.8,.8)*n.half_size.y, obj.at[1]+rng.randf_range(-.8,.8)*n.half_size.x, obj.at[2]]
		var at := Vector2(-actor.at[1],-actor.at[0])
		var seed_id: int = n.seed_value+i
		var options := {"seed":seed_id,"seat":i,"home":[-obj.at[1],-obj.at[0]],"radius":n.half_size.length(),
			"needs":n.get_meta("c3d_needs",{})}
		var id: int = world.spawn(n.species,at,options)
		var profile: Dictionary = world.kernel.dispatch({"op":"export_agent","id":id})
		if not profile.has("definition"):
			r.errors.append(obj.path + ": atualize o godot-fauna com export_agent e noetic.h")
			return []
		profile.kind = "fauna"
		profile.body = body
		profile.group = obj.path
		profile.seat = i
		profile.half = [n.half_size.x,n.half_size.y]
		profile.center = options.home
		profile.header = ProjectSettings.globalize_path("res://addons/godot_fauna/noetic.h")
		fauna_profiles.append(profile)
		actor.motion = profile
		objects.append(actor)
	return objects


func puppet(r, n, path: String) -> void:
	var sk := n.get_parent() as Skeleton3D
	if not sk:
		r.errors.append(path + ": Puppet3D requer Skeleton3D")
		return
	var motion := PuppetExport.inspect(n,sk)
	if motion.has("error"):
		r.errors.append(path + ": " + motion.error)
		return
	rigs.append({"parent":path.get_base_dir(),"motion":motion,"id":n.get_instance_id()})



func forest(r, n, obj: Dictionary, world: Transform3D) -> Array:
	var source := str(n.get_meta("c3d_map", "res://data/flora.json"))
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(source)) if FileAccess.file_exists(source) else null
	if not data is Dictionary or not data.get("stations") is Array or not data.get("species") is Dictionary:
		r.errors.append(obj.path + ": informe o mapa de FloraForest3D em c3d_map")
		return []
	# Run the same station decoder and variant selection without _ready,
	# including for a non-tool Vael script derived from FloraForest3D.
	var grove = load("res://addons/godot_flora/forest.gd").new()
	grove.load_map(data, n.grove if "grove" in n else true)
	var center: Vector3 = n.get_meta("c3d_center", anchor)
	var radius := clampf(n.get_meta("c3d_radius", 48.), 1., 96.)
	var limit := clampi(n.get_meta("c3d_limit", 12), 1, 24)
	var lod: float = n.lod_distances.x if "lod_distances" in n else 45.
	var candidates := []
	for record in grove.records:
		var delta: Vector3 = record.pose.origin - center
		var distance := Vector2(delta.x, delta.z).length()
		if distance <= radius and absf(delta.y) < 120.:
			candidates.append([distance, record])
	candidates.sort_custom(func(a,b): return a[0] < b[0])
	var result := []
	var tree = load("res://addons/godot_flora/tree.gd").new()
	if not tree.has_method("_c3d_export"):
		r.errors.append(obj.path + ": instale a versão de godot-flora com _c3d_export")
		tree.free()
		grove.free()
		return []
	for i in mini(limit, candidates.size()):
		var record: Dictionary = candidates[i][1]
		var t: Transform3D = record.pose
		t.origin -= center
		var path := str(obj.path) + "/" + str(record.id)
		var recipe: Dictionary = tree._c3d_export(grove._options(record, "params"))
		recipe.far = candidates[i][0] > minf(14., lod)
		var item: Dictionary = r.tree_object(recipe, world * t, path)
		if not item.is_empty():
			result.append(item)
	tree.free()
	grove.free()
	if result.is_empty():
		r.errors.append(obj.path + ": nenhuma árvore no recorte de c3d_center")
	else:
		r._warn("%s: %d de %d posições no recorte fixo da S31" % [obj.path,result.size(),data.stations.size()])
	return result
