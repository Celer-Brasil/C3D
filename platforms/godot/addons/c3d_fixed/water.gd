@tool
extends Resource
## Parametros do shader water e do pulso de impacto, na unidade da C3D.
@export_color_no_alpha var color := Color("1b666f")
@export_color_no_alpha var accent := Color("81e3db")
@export_range(0,16,0.01) var speed := 1.0
@export_range(0,1,0.001,"suffix:m") var height := 0.014
@export_range(0.05,8,0.01) var frequency := 2.0
@export_range(0,2,0.01) var foam := 0.26
@export var detail := false
@export_range(0.001,0.255,0.001,"suffix:m") var impulse := 0.06


func uniforms(errors: PackedStringArray) -> Dictionary:
	var result := {"color":color.to_rgba32() >> 8,"accent":accent.to_rgba32() >> 8,
		"speed":speed,"height":height,"frequency":frequency,"foam":foam,"detail":int(detail)}
	for field in [["speed",0,16],["height",0,1],["frequency",0.05,8],["foam",0,2],["impulse",0.001,0.255]]:
		var value: float = get(field[0])
		if not is_finite(value) or value < field[1] or value > field[2]:
			errors.append("water: " + field[0] + " fora da faixa da C3D")
	return result


func wake() -> ShaderMaterial:
	var mat := ShaderMaterial.new()
	mat.shader = preload("wake.gdshader")
	for field in ["color","accent","height","speed","frequency","foam","detail","impulse"]:
		mat.set_shader_parameter(field,get(field))
	return mat
