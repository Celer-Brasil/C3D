@tool
extends RigidBody3D
## Corpo isolado sobre plano horizontal. O mesmo passo de 1/120 s alimenta
## a previa e o clipe de raiz C3M1. A gravidade segue o eixo -Y do projeto.
const Light = preload("lighting.gd")
const FPS := 60
@export var impulso := Vector3.ZERO
@export_range(0.1,4.0,0.05,"suffix:s") var duracao := 1.4


func samples(errors: PackedStringArray) -> Array[Transform3D]:
	var out: Array[Transform3D] = []
	var collider := get_node_or_null("Contato") as CollisionShape3D
	var mat := physics_material_override
	if not collider or not collider.shape is SphereShape3D or collider.disabled or not mat \
			or not collider.transform.is_equal_approx(Transform3D.IDENTITY) or not scale.is_equal_approx(Vector3.ONE) \
			or mass <= 0 or gravity_scale < 0 or duracao < 0.1 or duracao > 4 or mat.absorbent:
		errors.append(str(name) + ": use esfera central, escala unitaria, massa positiva e PhysicsMaterial")
		return out
	var radius: float = collider.shape.radius
	var gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity") * gravity_scale
	var velocity := linear_velocity + impulso/mass
	var spin := angular_velocity
	var pose := transform
	const DT := 0.5/FPS
	if position.y < radius or not velocity.is_finite() or not spin.is_finite() or spin.length() > FPS*PI:
		errors.append(str(name) + ": confira o piso, a velocidade e a rotacao")
		return out
	out.append(pose)
	for i in roundi(duracao*FPS):
		for step in 2:
			velocity.y -= gravity*DT
			velocity *= maxf(0,1.0-linear_damp*DT)
			spin *= maxf(0,1.0-angular_damp*DT)
			pose.origin += velocity*DT
			if pose.origin.y < radius:
				pose.origin.y = radius
				var normal := maxf(0,-velocity.y)*(1.0+mat.bounce)
				velocity.y = -velocity.y*mat.bounce if velocity.y < -0.22 else 0.0
				var slide := Vector2(velocity.x,velocity.z).move_toward(Vector2.ZERO,mat.friction*normal)
				velocity.x = slide.x
				velocity.z = slide.y
				spin = spin.move_toward(Vector3.ZERO,mat.friction*normal/radius)
			if spin.length_squared() > 0.000001:
				pose.basis = pose.basis.rotated(spin.normalized(),spin.length()*DT).orthonormalized()
		out.append(pose)
	return out


func model(errors: PackedStringArray) -> Dictionary:
	var rows := []
	for pose in samples(errors):
		rows.append(Light.xyz(pose.origin) + Light.xyz(pose.basis.get_euler(EULER_ORDER_YZX)))
	var data := {"bones":[["base",-1,[0,0,0]]],"vertices":[],"faces":[],"clips":{"voo":[FPS,false,rows]}}
	for part in get_children():
		if not part is MeshInstance3D or not part.visible:
			continue
		var mat := part.material_override as StandardMaterial3D
		if not mat or not part.mesh or part.mesh.get_surface_count()!=1 or mat.albedo_texture \
				or mat.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED or not part.scale.is_equal_approx(Vector3.ONE):
			errors.append(str(part.name) + ": use malha opaca de cor solida com material_override e escala unitaria")
			continue
		var a: Array = part.mesh.surface_get_arrays(0)
		var indices: PackedInt32Array = a[Mesh.ARRAY_INDEX]
		if indices.is_empty() or a[Mesh.ARRAY_NORMAL] == null:
			errors.append(str(part.name) + ": use triangulos indexados com normais")
			continue
		var first: int = data.vertices.size()
		for i in a[Mesh.ARRAY_VERTEX].size():
			data.vertices.append([Light.xyz(part.transform * a[Mesh.ARRAY_VERTEX][i]), Light.xyz(part.basis * a[Mesh.ARRAY_NORMAL][i]),0])
		var c := mat.albedo_color
		var rgb := [roundi(c.r*c.r*255),roundi(c.g*c.g*255),roundi(c.b*c.b*255)]
		for j in range(0,indices.size(),3):
			data.faces.append([first+indices[j],first+indices[j+2],first+indices[j+1],rgb,int(mat.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED)])
	if not data.faces:
		errors.append(str(name) + ": inclua uma malha visivel")
	return data
