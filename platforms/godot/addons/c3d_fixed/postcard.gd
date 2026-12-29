@tool
extends RefCounted
## Exporta a projecao de um SubViewport transparente para uma camada RGB565.
## As coordenadas incluem a origem do SubViewportContainer na tela.
var camera: Camera3D
var area: Rect2
var inverse: Transform3D
var focal: float


func setup(frame: SubViewportContainer, view: SubViewport, eye: Camera3D, errors: PackedStringArray) -> bool:
	if not frame or not view or not eye or eye.get_parent()!=view or view.get_parent()!=frame:
		errors.append("Panorama: confira a camera e o SubViewport")
		return false
	if frame.stretch or frame.scale!=Vector2.ONE or frame.rotation or Vector2(view.size)!=frame.size or not view.transparent_bg:
		errors.append("Panorama: mantenha a janela transparente em escala 1:1")
		return false
	if eye.projection!=Camera3D.PROJECTION_PERSPECTIVE or eye.h_offset or eye.v_offset:
		errors.append("Panorama: use Camera3D em perspectiva sem deslocamento de lente")
		return false
	camera = eye
	area = Rect2(frame.position,frame.size)
	inverse = eye.transform.orthonormalized().affine_inverse()
	var span := area.size.y if eye.keep_aspect==Camera3D.KEEP_HEIGHT else area.size.x
	focal = span*0.5/tan(deg_to_rad(eye.fov)*0.5)
	return true


func project(point: Vector3) -> Vector3:
	var v := inverse*point
	var screen := area.get_center()+Vector2(v.x,-v.y)*(focal/maxf(0.001,-v.z))
	return Vector3(screen.x,screen.y,-v.z)


func capture(sun: DirectionalLight3D, env: Environment, errors: PackedStringArray) -> Dictionary:
	if not sun or sun.get_parent()!=camera.get_parent() or not env or env.ambient_light_source!=Environment.AMBIENT_SOURCE_COLOR:
		errors.append("Panorama: confira o sol direcional e a luz ambiente de cor fixa")
		return {}
	var axis := sun.basis.z.normalized()
	var warm := sun.light_color * (sun.light_energy if sun.visible else 0.0)
	var fill := env.ambient_light_color * env.ambient_light_energy
	var result := {"area":[area.position.x,area.position.y,area.end.x,area.end.y],
		"sun":[axis.x,axis.y,axis.z],"light":[warm.r,warm.g,warm.b],"fill":[fill.r,fill.g,fill.b],"pieces":[]}
	for body: MeshInstance3D in camera.get_parent().find_children("*","MeshInstance3D",true,false):
		var pose := body.transform
		var enabled := body.visible
		var parent := body.get_parent_node_3d()
		while parent:
			enabled = enabled and parent.visible
			pose = parent.transform * pose
			parent = parent.get_parent_node_3d()
		if not enabled:
			continue
		if not body.mesh or is_zero_approx(pose.basis.determinant()):
			errors.append(str(body.name)+": falta uma malha com escala valida")
			continue
		for i in body.mesh.get_surface_count():
			var piece := surface(body,i,pose,errors)
			if piece:
				result.pieces.append(piece)
	if not result.pieces:
		errors.append("Panorama: nenhuma malha visivel")
	return result


func surface(body: MeshInstance3D, id: int, pose: Transform3D, errors: PackedStringArray) -> Dictionary:
	var material := body.get_active_material(id)
	var arrays := body.mesh.surface_get_arrays(id)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX] if arrays[Mesh.ARRAY_INDEX]!=null else PackedInt32Array()
	var result := {"vertices":[],"indices":Array(indices) if indices else range(vertices.size())}
	var base := Color.WHITE
	var uv := false
	if material is StandardMaterial3D and material.albedo_texture==null and material.transparency==BaseMaterial3D.TRANSPARENCY_DISABLED:
		base = material.albedo_color
	elif material is ShaderMaterial and material.get_shader_parameter("tijolos") is Texture2D and arrays[Mesh.ARRAY_TEX_UV]!=null:
		var img: Image = material.get_shader_parameter("tijolos").get_image()
		img.clear_mipmaps()
		img.convert(Image.FORMAT_RGB8)
		result.texture = [img.get_width(),img.get_height(),Marshalls.raw_to_base64(img.get_data())]
		result.glow = Array(body.get_meta("faces_emissivas",PackedInt32Array()))
		uv = true
	else:
		errors.append(str(body.name)+": use StandardMaterial3D opaco de cor solida ou a tinta da maquete")
		return {}
	if result.indices.size()%3 or arrays[Mesh.ARRAY_NORMAL]==null:
		errors.append(str(body.name)+": use triangulos com normais")
		return {}
	var normal := pose.basis.inverse().transposed()
	for j in vertices.size():
		var p := project(pose*vertices[j])
		if p.z<=camera.near or p.z>=camera.far:
			errors.append(str(body.name)+": malha fora dos planos da camera")
			return {}
		var n: Vector3 = (normal*arrays[Mesh.ARRAY_NORMAL][j]).normalized()
		var c: Color = arrays[Mesh.ARRAY_COLOR][j] if uv else base
		var t: Vector2 = arrays[Mesh.ARRAY_TEX_UV][j] if uv else Vector2(0,-1)
		result.vertices.append([p.x,p.y,p.z,n.x,n.y,n.z,c.r,c.g,c.b,t.x,t.y])
	return result
