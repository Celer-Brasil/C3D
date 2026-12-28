// Exemplo de C3D_SHADER_FILE. Compilado dentro do namespace c3d.
static bool appShader(int id) { return id == 16; }

static Vec appVertex(const State&, const Shader& p, Vec& world, Vec normal) {
    // u0 = largura do deslocamento horizontal, em metros.
    world.x += p.u[0]*sine(int16_t(toInt(world.z*16384-p.time*32768)));
    return {world.z,normal.z,0};
}

static uint16_t appFragment(const State& s, const Shader& p, int, int, Vec attr) {
    // u1 = ciclos por metro. Uma faixa luminosa a cada volta.
    const float cycles = attr.x*p.u[1]-p.time;
    const uint32_t rgb = cycles-floorInt(cycles) < 0.25f ? p.accent : p.color;
    const int light = toInt(s.fade*(0.75f+0.25f*attr.y));
    return pack565(int(rgb>>16)*light>>8,int(rgb>>8 & 255)*light>>8,int(rgb & 255)*light>>8);
}
