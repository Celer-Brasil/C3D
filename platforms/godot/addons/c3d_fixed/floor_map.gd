@tool
extends NavigationRegion3D
## Malha plana para salas com BoxShape3D alinhadas. Mesmos limites no editor e no microSD.
@export_tool_button("Refazer piso navegável") var refresh = rebuild


func _ready() -> void:
	rebuild()


func rebuild() -> void:
	var room := get_parent_node_3d()
	if not room or not room.has_node("Obstaculos") or not navigation_mesh:
		return
	var boxes := []
	for shape in room.get_node("Obstaculos").get_children():
		if not shape.disabled and shape.shape is BoxShape3D:
			var pos: Vector3 = (shape.get_parent().transform * shape.transform).origin
			var half: Vector3 = shape.shape.size * 0.5
			boxes.append([pos.x-half.x,-pos.z-half.z,pos.x+half.x,-pos.z+half.z])
	build(room.dimensions,boxes)


func build(dimensions: Vector2, solids: Array) -> Dictionary:
	if not enabled or not navigation_mesh or not transform.is_equal_approx(Transform3D.IDENTITY) \
			or navigation_layers != 1 or use_edge_connections or top_level:
		return {}
	var radius := navigation_mesh.agent_radius
	var cell := navigation_mesh.cell_size
	if radius < 0.28 or radius > 1 or not is_equal_approx(cell,0.05):
		return {}
	var margin := ceili(radius/cell-0.0001)
	var limit := Vector2i(floori(dimensions.x/cell+0.0001),floori(dimensions.y/cell+0.0001))-Vector2i.ONE*margin
	if limit.x <= margin or limit.y <= margin:
		return {}
	var xs := [margin,limit.x]
	var ys := [margin,limit.y]
	var blocks: Array[Rect2i] = []
	for q in solids:
		var left := maxi(margin,floori(q[0]/cell+0.0001)-margin)
		var near_z := maxi(margin,floori(q[1]/cell+0.0001)-margin)
		var right := mini(limit.x,ceili(q[2]/cell-0.0001)+margin)
		var far_z := mini(limit.y,ceili(q[3]/cell-0.0001)+margin)
		if left >= right or near_z >= far_z:
			continue
		blocks.append(Rect2i(left,near_z,right-left,far_z-near_z))
		for x in [left,right]:
			if not xs.has(x): xs.append(x)
		for y in [near_z,far_z]:
			if not ys.has(y): ys.append(y)
	xs.sort()
	ys.sort()
	var mesh := navigation_mesh.duplicate() as NavigationMesh
	mesh.clear_polygons()
	var vertices := PackedVector3Array()
	for y in ys:
		for x in xs:
			vertices.append(Vector3(x*cell,0,-y*cell))
	mesh.vertices = vertices
	var stride := xs.size()
	for j in ys.size()-1:
		for i in stride-1:
			var occupied := false
			for box in blocks:
				if box.has_point(Vector2i(xs[i],ys[j])):
					occupied = true
					break
			if not occupied:
				var a := j*stride+i
				mesh.add_polygon(PackedInt32Array([a,a+1,a+stride+1,a+stride]))
	if not mesh.get_polygon_count():
		return {}
	navigation_mesh = mesh
	# Tres quadrilateros incidentes identificam uma esquina que exige desvio.
	var degree := PackedInt32Array()
	degree.resize(vertices.size())
	for i in mesh.get_polygon_count():
		for id in mesh.get_polygon(i):
			degree[id] += 1
	var corners := []
	for id in degree.size():
		if degree[id] == 3:
			corners.append([vertices[id].x,-vertices[id].z])
	var walls := []
	for box in blocks:
		# As paredes que tocam o limite nao deixam um corredor de largura zero.
		walls.append([(box.position.x-1 if box.position.x==margin else box.position.x)*cell,
			(box.position.y-1 if box.position.y==margin else box.position.y)*cell,
			(box.end.x+1 if box.end.x==limit.x else box.end.x)*cell,
			(box.end.y+1 if box.end.y==limit.y else box.end.y)*cell])
	return {"corners":corners,"walls":walls,"bounds":[margin*cell,limit.x*cell,limit.y*cell]}
