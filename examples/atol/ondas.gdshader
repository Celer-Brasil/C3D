shader_type spatial;
render_mode unshaded, cull_disabled;

uniform float tempo = 0.0;
uniform float temporal = 0.0;
varying float luz;

void vertex() {
	vec3 p = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float a = -2.43*p.z - 0.87*p.x - 2.2*tempo;
	float b = -4.14*p.z + 2.9*p.x - 3.1*tempo;
	float c = -7.62*p.z - 3.3*p.x + 3.7*tempo;
	float h = 0.096*sin(a) + 0.048*sin(b) + 0.016*sin(c);
	VERTEX.y = h * (1.0 + 0.83 * temporal) - 0.025;
	luz = h + 0.072*cos(a) + 0.061*cos(b) + 0.037*cos(c);
}

void fragment() {
	vec3 cor = mix(vec3(0.0, 0.52, 0.62), vec3(0.0, 0.40, 0.55), SCREEN_UV.y);
	cor = mix(cor, vec3(0.09, 0.19, 0.34), temporal);
	cor += vec3(0.06, 0.27, 0.17) * smoothstep(0.11, 0.22, luz);
	cor += vec3(0.62, 0.22, 0.25) * smoothstep(0.22, 0.28, luz);
	cor -= vec3(0.0, 0.11, 0.09) * smoothstep(0.14, 0.24, -luz);
	ALBEDO = OUTPUT_IS_SRGB ? cor : pow(cor, vec3(2.2));
}
