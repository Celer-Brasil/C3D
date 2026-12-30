shader_type spatial;
render_mode unshaded;

uniform vec4 mel : source_color = vec4(1.0);
uniform vec4 sol : source_color = vec4(1.0);
uniform float brilho = 0.7;

void fragment() {
	ALBEDO = COLOR.rgb * mix(mel.rgb, sol.rgb, brilho);
}
