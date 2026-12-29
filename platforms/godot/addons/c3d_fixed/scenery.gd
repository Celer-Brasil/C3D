@tool
extends RefCounted
## Descreve somente os elementos que chegam ao renderizador dos fundos.
const Finish = preload("finish.gd")
const Piece = preload("piece.gd")
const AreaPanel = preload("area_light.gd")


static func material(mat: Material, errors: PackedStringArray, path: String) -> Dictionary:
	if not mat:
		mat = StandardMaterial3D.new()
	if not mat is StandardMaterial3D:
		errors.append(path+": use StandardMaterial3D ou C3DAcabamento")
		return {}
	if mat.albedo_texture or mat.normal_enabled or mat.roughness_texture or mat.metallic_texture or mat.emission_texture or mat.transparency or mat.next_pass or mat.vertex_color_use_as_albedo:
		errors.append(path+": use cores opacas e acabamentos procedurais, sem texturas ou passes adicionais")
	var data := {"color":mat.albedo_color.to_rgba32() >> 8, "rough":mat.roughness, "metal":mat.metallic}
	if mat.emission_enabled:
		data.glow = mat.emission_energy_multiplier
		data.emission = mat.emission.to_rgba32() >> 8
	if mat is Finish:
		data.kind = mat.acabamento
		data.scale = mat.escala
		if mat.sombra_personalizada:
			data.dark = mat.sombra.to_rgba32() >> 8
	return data


static func shape(mesh: Mesh, errors: PackedStringArray, path: String) -> Dictionary:
	if not mesh or mesh.get_surface_count()!=1:
		errors.append(path+": escolha uma malha com uma superficie")
		return {}
	if mesh is PrimitiveMesh and mesh.flip_faces:
		errors.append(path+": use a orientacao normal das faces")
	if mesh is BoxMesh:
		return {"type":"box","size":[mesh.size.x,mesh.size.y,mesh.size.z]}
	if mesh is CylinderMesh and mesh.cap_top and mesh.cap_bottom:
		return {"type":"cylinder","top":mesh.top_radius,"bottom":mesh.bottom_radius,
			"height":mesh.height,"segments":mesh.radial_segments}
	if mesh is SphereMesh and not mesh.is_hemisphere:
		return {"type":"sphere","radius":mesh.radius,"height":mesh.height,
			"segments":mesh.radial_segments,"rings":mesh.rings}
	if mesh is TorusMesh:
		return {"type":"torus","inner":mesh.inner_radius,"outer":mesh.outer_radius,
			"segments":mesh.rings,"rings":mesh.ring_segments}
	if mesh is ArrayMesh and mesh.surface_get_primitive_type(0)!=Mesh.PRIMITIVE_TRIANGLES:
		errors.append(path+": use uma superficie de triangulos")
		return {}
	var arrays := mesh.surface_get_arrays(0)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices := PackedInt32Array()
	if arrays[Mesh.ARRAY_INDEX] != null:
		indices = arrays[Mesh.ARRAY_INDEX]
	var count := indices.size() if indices else vertices.size()
	if not count or count % 3 != 0:
		errors.append(path+": faltam triangulos completos")
	return {"type":"mesh","vertices":Marshalls.raw_to_base64(vertices.to_byte_array()),
		"indices":Marshalls.raw_to_base64(indices.to_byte_array())}


static func describe(author, root: Node3D, variants: Array) -> Array:
	var pieces := []
	for node in root.find_children("*","Node3D",true,false):
		var parent: Node3D = node
		while parent and parent.visible and parent != root:
			parent = parent.get_parent_node_3d()
		if parent != root or not root.visible:
			continue
		var path := str(root.name)+"/"+str(root.get_path_to(node))
		if node is Light3D or node is MultiMeshInstance3D or node is CSGShape3D:
			author.errors.append(path+": use MeshInstance3D, C3DLuzDeArea ou a iluminacao da sala")
		if not node is MeshInstance3D and not node is AreaPanel:
			continue
		var t: Transform3D = author.transform_of(node,root)
		if not t.is_finite() or abs(t.basis.determinant()) < 1e-10:
			author.errors.append(path+": transformacao invalida ou escala nula")
			continue
		var matrix := []
		for i in 3:
			matrix.append([t.basis.x[i],t.basis.y[i],t.basis.z[i],t.origin[i]])
		var piece := {"matrix":matrix}
		if node is AreaPanel or node is Piece:
			if node.variante and node.variante not in variants:
				author.errors.append(path+": variante desconhecida "+node.variante)
			if node.variante:
				piece.variant = node.variante
		if node is AreaPanel:
			if node.tamanho.x<=0 or node.tamanho.y<=0 or not t.basis.is_conformal() or t.basis.determinant()<0:
				author.errors.append(path+": ajuste Tamanho e use escala uniforme positiva na luz")
			piece.type = "panel"
			piece.size = [node.tamanho.x*t.basis.x.length(),node.tamanho.y*t.basis.y.length()]
			piece.power = node.potencia
			piece.color = node.cor.to_rgba32() >> 8
		else:
			var data := shape(node.mesh,author.errors,path)
			if data.is_empty():
				continue
			piece.merge(data)
			piece.material = material(node.get_active_material(0),author.errors,path)
			if node is Piece:
				piece.bevel = node.chanfro
				piece.thickness = node.espessura
		pieces.append(piece)
	return pieces


## Zonas de corte, portas, colisoes e interacoes nao alteram os pixels.
static func signature(room: Dictionary, variant := "") -> String:
	var inputs := [room.ambient,room.lights]
	for view in room.views:
		inputs.append([view.eye,view.right,view.up,view.fwd,view.focal])
	for piece in room.geometry:
		if not piece.has("variant") or piece.variant==variant:
			inputs.append(piece)
	return JSON.stringify(inputs,"",true,true).sha256_text()


static func check_plates(room: Dictionary, errors: PackedStringArray) -> void:
	for key in room.plates:
		var folder := "res://fundos/%s/" % key
		var file := folder+"c3d.json"
		var meta = JSON.parse_string(FileAccess.get_file_as_string(file)) if FileAccess.file_exists(file) else null
		if not meta is Dictionary or meta.get("signature")!=room.plates[key] or not meta.get("views") is Array or meta.views.size()!=room.views.size():
			errors.append(room.name+": renderize os fundos novamente ("+key+")")
			continue
		for i in room.views.size():
			var view: Dictionary = room.views[i]
			if key==room.name and (view.plate!=folder+str(i)+".png" or view.depth!=folder+str(i)+".depth"):
				errors.append(room.name+"/"+view.name+": confira os caminhos de cor e profundidade")
			for ext in ["png","depth"]:
				var path: String = folder+str(i)+"."+ext
				if not FileAccess.file_exists(path) or not meta.views[i] is Dictionary or FileAccess.get_sha256(path)!=meta.views[i].get(ext):
					errors.append("Fundo ausente ou alterado: "+path)
