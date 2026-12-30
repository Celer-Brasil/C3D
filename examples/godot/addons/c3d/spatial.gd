@tool
extends RefCounted

# Traduzir somente o fragmento inteiro reconhecido. Nunca executar o texto
# do shader nem descartar silenciosamente um vertex(), ALPHA ou discard.
static func _match(pattern: String, source: String) -> RegExMatch:
	var regex := RegEx.new()
	regex.compile(pattern)
	return regex.search(source)


static func _rgb(term: String, uniforms: Dictionary) -> Variant:
	if term.ends_with(".rgb"):
		var key := term.trim_suffix(".rgb")
		if uniforms.get(key) is Color:
			return uniforms[key].srgb_to_linear()
	if term.begins_with("vec3(") and term.ends_with(")"):
		var components := term.substr(5, term.length() - 6).split(",")
		for value in components:
			if not value.is_valid_float() or not is_finite(value.to_float()):
				return null
		if components.size() == 1:
			return Color.WHITE * components[0].to_float()
		if components.size() == 3:
			return Color(components[0].to_float(), components[1].to_float(), components[2].to_float())
	return null


static func _expression(term: String, uniforms: Dictionary) -> Variant:
	var blend := _match(r"^mix\((\w+\.rgb),(\w+\.rgb),(\w+|[0-9]+\.[0-9]+)\)$", term)
	if not blend:
		return _rgb(term, uniforms)
	var a: Variant = _rgb(blend.get_string(1), uniforms)
	var b: Variant = _rgb(blend.get_string(2), uniforms)
	var weight := blend.get_string(3)
	var t: Variant = weight.to_float() if weight.is_valid_float() else uniforms.get(weight)
	if a is Color and b is Color and t is float and is_finite(t):
		return a.lerp(b, t)
	return null


static func convert(material: ShaderMaterial) -> StandardMaterial3D:
	if not material.shader:
		return null
	var regex := RegEx.new()
	regex.compile(r"(?s)/\*.*?\*/|//[^\n]*")
	var code := regex.sub(material.shader.code, " ", true)
	var header := _match(r"^\s*shader_type\s+spatial\s*;\s*render_mode\s+unshaded\s*(,\s*cull_disabled\s*)?;", code)
	if not header:
		return null
	var result := StandardMaterial3D.new()
	result.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	if header.get_string(1):
		result.cull_mode = BaseMaterial3D.CULL_DISABLED
	code = code.substr(header.get_end())
	var uniforms := {}
	while true:
		var decl := _match(r"^\s*uniform\s+(vec4|float)\s+(\w+)\s*(:\s*source_color)?\s*(=\s*[^;]+)?;", code)
		if not decl:
			break
		var key := decl.get_string(2)
		var value: Variant = material.get_shader_parameter(key)
		if decl.get_string(1) == "vec4":
			if not decl.get_string(3) or not value is Color:
				return null
		elif not value is float:
			return null
		uniforms[key] = value
		code = code.substr(decl.get_end())
	var body := _match(r"^\s*void\s+fragment\s*\(\s*\)\s*\{\s*ALBEDO\s*=\s*([^;]+);\s*\}\s*$", code)
	if not body:
		return null
	regex.compile(r"\s+")
	var term := regex.sub(body.get_string(1), "", true)
	if term == "COLOR.rgb" or term.begins_with("COLOR.rgb*"):
		result.vertex_color_use_as_albedo = true
		result.vertex_color_is_srgb = false
		term = "vec3(1.0)" if term == "COLOR.rgb" else term.trim_prefix("COLOR.rgb*")
	var color: Variant = _expression(term, uniforms)
	if not color is Color:
		return null
	result.albedo_color = Color(color.r, color.g, color.b).clamp().linear_to_srgb()
	return result
