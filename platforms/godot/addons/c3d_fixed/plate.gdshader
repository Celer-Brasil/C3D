shader_type spatial;
render_mode unshaded, cull_disabled, fog_disabled, shadows_disabled;

uniform sampler2D plate : source_color, filter_linear, repeat_disable;
uniform sampler2D distance_map : filter_nearest, repeat_disable;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
}

void fragment() {
	float z = texture(distance_map, SCREEN_UV).r;
	vec4 clip = PROJECTION_MATRIX * vec4(0.0, 0.0, -max(z, 0.4), 1.0);
	float depth = clip.z / clip.w;
	// NDC do OpenGL em [-1,1]. Mobile e Forward+ usam [0,1].
	if (CLIP_SPACE_FAR < 0.0) {
		depth = depth * 0.5 + 0.5;
	}
	DEPTH = clamp(depth, 0.000001, 1.0);
	ALBEDO = texture(plate, SCREEN_UV).rgb;
}
