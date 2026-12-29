extends Camera3D
## A zona usa metros no piso da C3D. Z do Godot cresce no sentido oposto a Y da C3D.

@export var zone: Rect2
@export_file("*.png") var plate: String
@export_file("*.depth") var depth: String
var zbuffer: Image


func accepts(point: Vector3) -> bool:
	var p := Vector2(point.x, -point.z)
	return p.x >= zone.position.x and p.y >= zone.position.y and p.x <= zone.end.x and p.y <= zone.end.y


func activate(surface: MeshInstance3D, variant := "") -> void:
	var folder := plate.get_base_dir()
	var color_file := plate
	var z_file := depth
	if not variant.is_empty():
		folder = folder.get_base_dir().path_join(variant)
		color_file = folder.path_join(plate.get_file())
		z_file = folder.path_join(depth.get_file())
	var color := load(color_file) as Texture2D
	var data := FileAccess.get_file_as_bytes(z_file)
	if data.size() >= 4 and data.decode_u32(0) == 0x5A443343: # C3DZ + zlib
		data = data.slice(4).decompress(color.get_width()*color.get_height()*4,FileAccess.COMPRESSION_DEFLATE)
	assert(color and data.size() == color.get_width() * color.get_height() * 4, "Refaca o bake de " + plate)
	zbuffer = Image.create_from_data(color.get_width(), color.get_height(), false, Image.FORMAT_RF, data)
	var mat := surface.material_override as ShaderMaterial
	mat.set_shader_parameter("plate", color)
	mat.set_shader_parameter("distance_map", ImageTexture.create_from_image(zbuffer))
	surface.global_position = global_position
	make_current()


func unobstructed(world: Vector3, margin := 20.0) -> bool:
	var distance := -to_local(world).z
	if distance <= near or not zbuffer:
		return false
	var p := unproject_position(world)
	if not Rect2(Vector2.ZERO, Vector2(zbuffer.get_size())).grow(-margin).has_point(p):
		return false
	return distance <= zbuffer.get_pixel(int(p.x), int(p.y)).r + 0.04
