shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, fog_disabled;

uniform vec4 color : source_color;
uniform vec4 accent : source_color;
uniform float speed;
uniform float height;
uniform float frequency;
uniform float foam;
uniform bool detail;
uniform float impulse;
uniform float age;
uniform float progress;
varying float crest;

// Campo de duas ondas de core/water.h, raio de impacto de core/shaders.inc.
void vertex() {
	vec2 w = (MODEL_MATRIX * vec4(VERTEX,1.0)).xz * vec2(1.0,-1.0);
	float t = age * speed;
	vec2 a = vec2(dot(w,vec2(26000.,11000.)),dot(w,vec2(-16000.,44000.)));
	vec2 phase = (a * frequency - t*vec2(20480.,28672.)) * (TAU/65536.);
	float wave = dot(sin(phase),vec2(0.62,0.38));
	float d = length(w - MODEL_MATRIX[3].xz * vec2(1.0,-1.0)) - 1.65*t;
	float mask = max(0.,1.0-d*d/0.5184);
	float pulse = impulse*max(0.,1.0-0.5*t)*mask*mask*cos(d*8.389);
	VERTEX.y += wave*height + pulse;
	crest = clamp(0.74+0.2*wave+4.0*pulse,0.,1.);
	if (detail) {
		crest *= 0.88 + 0.12*sin(dot(w,vec2(42.,28.))+t*7.);
	}
}

void fragment() {
	ALBEDO = mix(color.rgb,accent.rgb,crest);
	ALBEDO = mix(ALBEDO,vec3(1.0),clamp(foam*crest,0.,1.));
	ALPHA = 0.85*(1.0-progress);
}
