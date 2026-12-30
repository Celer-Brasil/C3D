shader_type spatial;
render_mode unshaded, world_vertex_coords, cull_disabled, depth_draw_never;

// Projetar a malha sobre o plano receptor. Para o reflexo, interceptar
// o raio entre a camera e o vertice espelhado. Deformar junto com a agua.
uniform bool espelho;
uniform bool oceano;
uniform vec2 direcao;
uniform float piso;
uniform float tempo;
uniform float temporal;

void vertex() {
	vec3 p = VERTEX;
	float altura = max(0.0, p.y - piso);
	if (espelho) {
		p.y = piso - altura;
		vec3 raio = CAMERA_POSITION_WORLD - p;
		p.xz += raio.xz * altura / max(raio.y, 0.01);
		p.x += (sin(8.0*p.z - tempo*3.0) + sin(17.0*p.z + tempo*6.0)) * (0.05 + 0.08*temporal);
	} else {
		p.xz += direcao * altura;
	}
	p.y = piso + 0.015;
	if (oceano) {
		float a = -2.43*p.z - 0.87*p.x - 2.2*tempo;
		float b = -4.14*p.z + 2.9*p.x - 3.1*tempo;
		float c = -7.62*p.z - 3.3*p.x + 3.7*tempo;
		p.y += (0.096*sin(a) + 0.048*sin(b) + 0.016*sin(c)) * (1.0 + 0.83*temporal);
	}
	VERTEX = p;
}

void fragment() {
	ALBEDO = espelho ? COLOR.rgb : vec3(0.01, 0.02, 0.08);
	float brilho = 0.5 + 0.5*sin(FRAGCOORD.y * 0.55 + tempo*5.0);
	ALPHA = espelho ? 0.21*brilho : 0.12;
}
