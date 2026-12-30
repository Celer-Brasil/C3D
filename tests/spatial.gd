extends SceneTree

func _initialize() -> void:
	var parser = load(OS.get_environment("C3D_ROOT") + "/examples/godot/addons/c3d/spatial.gd")
	var mat := ShaderMaterial.new()
	var shader := Shader.new()
	const HEADER := "shader_type spatial; render_mode unshaded, cull_disabled; "
	shader.code = HEADER + "uniform vec4 a : source_color; uniform vec4 b : source_color;
		uniform float peso; void fragment() { ALBEDO = COLOR.rgb * mix(a.rgb, b.rgb, peso); }"
	mat.shader = shader
	mat.set_shader_parameter("a", Color.RED)
	mat.set_shader_parameter("b", Color.BLUE)
	mat.set_shader_parameter("peso", 0.25)
	var out: StandardMaterial3D = parser.convert(mat)
	assert(out.vertex_color_use_as_albedo and out.cull_mode == BaseMaterial3D.CULL_DISABLED)
	assert(out.albedo_color.srgb_to_linear().is_equal_approx(Color(0.75, 0, 0.25)))
	shader.code = HEADER + "/* ok */void fragment() { ALBEDO = vec3(0.25, 0.0, 1.0); }"
	out = parser.convert(mat)
	assert(not out.vertex_color_use_as_albedo and is_equal_approx(out.albedo_color.srgb_to_linear().r, 0.25))
	for body in ["ALBEDO = vec3(TIME);", "ALBEDO = vec3(0.5); ALPHA = 0.2;", "ALBEDO = NORMAL;"]:
		shader.code = HEADER + "void fragment() { " + body + " }"
		assert(parser.convert(mat) == null)
	print("SPATIAL OK")
	quit()
