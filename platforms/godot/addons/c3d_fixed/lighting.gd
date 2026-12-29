@tool
extends RefCounted
## Luzes dinamicas. A frente de um emissor no Godot e -Z, a do ator na C3D e +X.


static func xyz(v: Vector3) -> Array:
	return [v.x,-v.z,v.y]


## Offset local de uma malha filha de osso. A C3D aplica Rz Ry Rx e escala uniforme.
static func attachment(node: Node3D, errors: PackedStringArray) -> Dictionary:
	var size := node.scale.x
	if not node.transform.is_finite() or not (size > 0 and node.scale.is_equal_approx(Vector3.ONE * size)):
		errors.append(str(node.name) + ": use escala uniforme positiva")
		return {}
	var turn := node.basis.orthonormalized().get_euler(EULER_ORDER_YZX)
	return {"at":xyz(node.position),"scale":size,"roll":rad_to_deg(turn.x),
		"pitch":rad_to_deg(-turn.z),"yaw":rad_to_deg(turn.y)}


static func describe(light: Light3D, transform: Transform3D, errors: PackedStringArray) -> Dictionary:
	var label := str(light.name)
	if not transform.is_finite() or not transform.basis.is_equal_approx(transform.basis.orthonormalized()):
		errors.append(label + ": use uma luz sem escala")
	if light.light_negative or not is_finite(light.light_energy) or light.light_energy < 0:
		errors.append(label + ": energia de luz invalida")
	var result := {"color":light.light_color.to_rgba32() >> 8,"power":light.light_energy}
	if not light is DirectionalLight3D:
		result.at = xyz(transform.origin)
	if light is SpotLight3D or light is DirectionalLight3D:
		result.direction = xyz(-transform.basis.z)
		result.type = "spot" if light is SpotLight3D else "directional"
	if light is SpotLight3D:
		result.outer = light.spot_angle
		# A borda suave da C3D ocupa uma fracao inversa da atenuacao.
		result.inner = light.spot_angle * (1.0 - 1.0/maxf(light.spot_angle_attenuation,1.0))
		if not (result.outer >= 1 and result.outer <= 90 and result.inner >= 0 and result.inner <= result.outer):
			errors.append(label + ": cone do holofote fora de 1 a 90 graus")
	elif not (light is OmniLight3D or light is DirectionalLight3D):
		errors.append(label + ": tipo de luz sem suporte")
	return result


## Tambem compilada para ES5. Use origem zero para girar uma direcao.
func place(offset: Array, px: float, py: float, angle: float) -> Array:
	var c := cos(angle)
	var s := sin(angle)
	return [px+offset[0]*c-offset[1]*s,py+offset[0]*s+offset[1]*c,offset[2]]
