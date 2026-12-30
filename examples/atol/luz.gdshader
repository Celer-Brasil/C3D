shader_type canvas_item;
render_mode unshaded;

uniform sampler2D mundo : hint_screen_texture, repeat_disable, filter_nearest;
uniform float hora;
uniform vec2 lanterna;
uniform vec2 impacto;
uniform float clarao;

void fragment() {
	vec2 p = FRAGCOORD.xy;
	vec3 base = textureLod(mundo, SCREEN_UV, 0.0).rgb;
	float t = hora - SCREEN_UV.y;
	float noite = clamp(min((t-1.0)/10.0, (30.0-t)/10.0), 0.0, 1.0);
	float sol = 1.0 - abs(noite*2.0 - 1.0);
	vec3 luz = mix(vec3(1.0), vec3(0.27, 0.41, 0.74), noite);
	luz += vec3(0.30, -0.04, -0.23) * sol;
	vec3 cor = base * luz + vec3(0.035, 0.025, 0.10) * noite;
	float halo = max(0.0, 1.0 - distance(p, lanterna)/64.0);
	cor += vec3(0.88, 0.51, 0.12) * halo * halo * noite;
	cor += vec3(0.57, 0.78, 1.0) * clarao * max(0.0, 1.0 - distance(p, impacto)/310.0);
	COLOR = vec4(cor, 1.0);
}
