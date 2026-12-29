extends RefCounted
## A mesma aproximacao de floorCast em core/geometry.inc. Plano de 2 x 2 m.
static func project_floor(actor: Node3D, lights: Array, radius: float) -> void:
	var center := actor.global_position + Vector3.UP*0.01
	var weight := 0.2
	var shift := Vector2.ZERO
	for light in lights:
		if not light is OmniLight3D or not light.visible or light.global_position.y <= center.y:
			continue
		var d: Vector3 = center - light.global_position
		var c: Color = light.light_color
		var r2 := d.length_squared()+0.05
		var k: float = (c.r*c.r + c.g*c.g + c.b*c.b)*light.light_energy/r2
		shift += Vector2(d.x,d.z)*(k/sqrt(r2))
		weight += k
	shift /= weight
	var length2 := shift.length_squared()
	var scale := Vector3(0.86+1.1*length2/sqrt(length2+0.01),1,0.86)*radius
	var basis := Basis(Vector3.UP,-shift.angle()).scaled_local(scale)
	var plane := actor.get_node("Sombra") as MeshInstance3D
	plane.global_transform = Transform3D(basis,center+Vector3(shift.x,0,shift.y)*(0.77*radius))
