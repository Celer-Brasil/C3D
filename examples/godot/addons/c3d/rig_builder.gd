@tool
extends RefCounted
## Shared in-memory builder. The caller owns the returned scene.
const Transfer = preload("retarget.gd")
var error := ""
var over_budget := false
var report := ""


## Keep the nearest retained ancestor. A discarded root above the pelvis
## may also carry weights. Unrelated branches cannot be assigned implicitly.
func hierarchy(src: Skeleton3D, dst: Skeleton3D, cfg: Dictionary) -> Array[int]:
	var kept := {}
	for name in cfg.bones:
		var index := src.find_bone(cfg.bones[name])
		if index<0 or index in kept:
			error = "Osso ausente ou repetido — "+str(cfg.bones[name])
			return []
		kept[index] = name
	var ids: Array[int] = []
	var pending := src.get_parentless_bones()
	var axis := Transfer.axes(cfg)
	while not pending.is_empty():
		var i: int = pending[0]
		pending.remove_at(0)
		pending.append_array(src.get_bone_children(i))
		if i not in kept:
			continue
		var parent := src.get_bone_parent(i)
		while parent>=0 and parent not in kept:
			parent = src.get_bone_parent(parent)
		if parent<0 and ids.size()>0:
			error = "Mantenha um ancestral comum para todos os ossos."
			return []
		var bone := dst.add_bone(kept[i])
		var offset := src.get_bone_global_rest(i).origin
		if parent>=0:
			dst.set_bone_parent(bone,ids.find(parent))
			offset -= src.get_bone_global_rest(parent).origin
		dst.set_bone_rest(bone,Transform3D(Basis.IDENTITY,axis*offset))
		ids.append(i)
	dst.reset_bone_poses()
	var remap: Array[int] = []
	for b in src.get_bone_count():
		var p := b
		while p>=0 and p not in kept:
			p = src.get_bone_parent(p)
		if p<0:
			var ancestor := src.get_bone_parent(ids[0])
			while ancestor>=0 and ancestor!=b:
				ancestor = src.get_bone_parent(ancestor)
			if ancestor==b:
				p = ids[0]
		remap.append(ids.find(p))
	return remap


func influence(data: Array, vertex: int, stride: int, binds: Array[int]) -> int:
	var sums := {}
	var best := -1
	var maximum := 0.0
	for k in range(vertex*stride,(vertex+1)*stride):
		var w: float = data[Mesh.ARRAY_WEIGHTS][k]
		if w<=0.0:
			continue
		var slot: int = data[Mesh.ARRAY_BONES][k]
		if slot<0 or slot>=binds.size() or binds[slot]<0:
			return -1
		var b := binds[slot]
		sums[b] = sums.get(b,0.0)+w
		if sums[b]>maximum:
			best = b
			maximum = sums[b]
	return best


func collect(body: MeshInstance3D, src: Skeleton3D, remap: Array[int], axis: Basis, raw: Dictionary) -> bool:
	var skin := body.skin
	if not skin or body.get_node_or_null(body.skeleton)!=src or not body.mesh:
		return false
	var binds: Array[int] = []
	var matrices: Array[Transform3D] = []
	for i in skin.get_bind_count():
		var id := skin.get_bind_bone(i)
		if not skin.get_bind_name(i).is_empty():
			id = src.find_bone(skin.get_bind_name(i))
		if id<0 or id>=remap.size():
			return false
		binds.append(remap[id])
		matrices.append(src.get_bone_global_rest(id)*skin.get_bind_pose(i))
	# Skin transforms all refer to the same bind space.
	if matrices.is_empty():
		return false
	var transform := Transform3D(axis,Vector3.ZERO)*matrices[0]
	for m in matrices:
		if m.origin.distance_to(matrices[0].origin)>0.001 or m.basis.get_rotation_quaternion().angle_to(matrices[0].basis.get_rotation_quaternion())>0.005:
			error = "Aplique a pose de repouso antes de simplificar."
			return false
	if transform.basis.determinant()<=0:
		error = "Aplique a escala negativa antes de simplificar."
		return false
	var normal := transform.basis.inverse().transposed()
	for surface in body.mesh.get_surface_count():
		if body.mesh.surface_get_primitive_type(surface)!=Mesh.PRIMITIVE_TRIANGLES:
			return false
		var a := body.mesh.surface_get_arrays(surface)
		var offset: int = raw.v.size()
		var count: int = a[Mesh.ARRAY_VERTEX].size()
		if not count or a[Mesh.ARRAY_NORMAL]==null or a[Mesh.ARRAY_WEIGHTS]==null or a[Mesh.ARRAY_BONES]==null:
			return false
		var stride := int(a[Mesh.ARRAY_WEIGHTS].size()/float(count))
		if stride not in [4,8]:
			return false
		var mat := body.get_active_material(surface) as BaseMaterial3D
		var color := mat.albedo_color if mat else Color.WHITE
		if mat and mat.albedo_texture:
			print("Texture omitted. Baking albedo tint and vertex colors only.")
		for v in count:
			var bone := influence(a,v,stride,binds)
			if bone<0:
				error = "Peso sem ancestral no vértice "+str(v)
				return false
			raw.v.append(transform*a[Mesh.ARRAY_VERTEX][v])
			raw.n.append((normal*a[Mesh.ARRAY_NORMAL][v]).normalized())
			raw.b.append(bone)
			raw.c.append(color*a[Mesh.ARRAY_COLOR][v] if a[Mesh.ARRAY_COLOR]!=null else color)
		if a[Mesh.ARRAY_INDEX]==null:
			raw.i.append_array(range(offset,offset+count))
		else:
			for i in a[Mesh.ARRAY_INDEX]:
				raw.i.append(offset+i)
	return true


## Optional spatial clustering stays within each rigid part and color.
## Preserve original indices, face winding and normals when already in budget.
func reduce(raw: Dictionary, cell: float) -> Dictionary:
	if cell==0:
		return raw
	var out := {"v":[],"n":[],"b":[],"c":[],"i":[]}
	var lookup := {}
	var remap := PackedInt32Array()
	var counts := PackedInt32Array()
	for i in raw.v.size():
		var p: Vector3 = raw.v[i]
		var key := [Vector3i((p/cell).round()),raw.b[i],raw.c[i].to_rgba32()]
		if key not in lookup:
			lookup[key] = out.v.size()
			out.v.append(Vector3.ZERO)
			out.n.append(Vector3.ZERO)
			out.b.append(raw.b[i])
			out.c.append(raw.c[i])
			counts.append(0)
		var k: int = lookup[key]
		remap.append(k)
		counts[k] += 1
		out.v[k] += p
		out.n[k] += raw.n[i]
	for i in counts.size():
		out.v[i] /= counts[i]
		out.n[i] = out.n[i].normalized() if not out.n[i].is_zero_approx() else Vector3.UP
	var seen := {}
	for f in range(0,raw.i.size(),3):
		var a := remap[raw.i[f]]
		var b := remap[raw.i[f+1]]
		var c := remap[raw.i[f+2]]
		if a==b or b==c or a==c:
			continue
		var face := Vector3i(a,b,c) if a<b and a<c else Vector3i(b,c,a) if b<c else Vector3i(c,a,b)
		if face not in seen:
			out.i.append_array([a,b,c])
			seen[face] = true
	return out


func mesh_for(data: Dictionary) -> ArrayMesh:
	var surface := SurfaceTool.new()
	surface.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in data.v.size():
		surface.set_normal(data.n[i])
		surface.set_color(data.c[i])
		surface.set_bones(PackedInt32Array([data.b[i],0,0,0]))
		surface.set_weights(PackedFloat32Array([1,0,0,0]))
		surface.add_vertex(data.v[i])
	for i in data.i:
		surface.add_index(i)
	return surface.commit()


func build(scene: Node, profile: Dictionary, fit: bool) -> Node3D:
	var source := Transfer.skeleton(scene)
	error = "Use um Skeleton3D com transformação identidade e entre 1 e 24 ossos mapeados."
	report = ""
	over_budget = false
	if not source or not source.global_transform.is_equal_approx(Transform3D.IDENTITY):
		return null
	if profile.get("bones",{}).size() not in range(1,25):
		return null
	var actor := Node3D.new()
	if not _populate(actor,scene,source,profile.duplicate(true),fit):
		actor.free()
		return null
	error = ""
	return actor


func _populate(actor: Node3D, scene: Node, source: Skeleton3D, cfg: Dictionary, fit: bool) -> bool:
	error = "Verifique a malha, normais e vínculos da pele ao esqueleto."
	actor.name = "Actor"
	var rig := Skeleton3D.new()
	rig.name = "Esqueleto"
	actor.add_child(rig)
	rig.owner = actor
	var remap := hierarchy(source,rig,cfg)
	if remap.is_empty():
		return false
	# This rig keeps the source rest directions, including a possible T pose.
	cfg.erase("down")
	rig.set_meta("c3d_profile",cfg)
	var raw := {"v":[],"n":[],"b":[],"c":[],"i":[]}
	for body in scene.find_children("*","MeshInstance3D"):
		if not collect(body,source,remap,Transfer.axes(cfg),raw):
			return false
	var data := raw
	var cell := 0.0
	while data.v.size()>2048 or data.i.size()>12000:
		if not fit or cell>=0.08:
			error = "%d vértices e %d triângulos excedem o limite. " % [data.v.size(),data.i.size()/3]
			error += "Reduza a geometria na origem." if fit else "Ative a redução da malha."
			over_budget = true
			return false
		cell += 0.005
		data = reduce(raw,cell)
	if data.i.is_empty() or data.i.size()%3!=0:
		return false
	for i in data.v.size():
		var local: Vector3 = (data.v[i]-rig.get_bone_global_rest(data.b[i]).origin).abs()
		if not local.is_finite() or local[local.max_axis_index()]*2048>=32767.5:
			error = "Vértice fora do limite da C3D. Use metros no modelo de origem."
			return false
	var body := MeshInstance3D.new()
	body.name = "Modelo"
	rig.add_child(body)
	body.owner = actor
	body.mesh = mesh_for(data)
	body.skin = rig.create_skin_from_rest_transforms()
	body.skeleton = ^".."
	var material := StandardMaterial3D.new()
	material.vertex_color_use_as_albedo = true
	material.vertex_color_is_srgb = true
	body.material_override = material
	var player := AnimationPlayer.new()
	player.name = "AnimationPlayer"
	actor.add_child(player)
	player.owner = actor
	player.add_animation_library("",AnimationLibrary.new())
	report = str(source.get_bone_count()," → ",rig.get_bone_count()," bones, ",raw.v.size()," → ",data.v.size()," vertices, ",data.i.size()/3.0," triangles, cell ",cell)
	return true
