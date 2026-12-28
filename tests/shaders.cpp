#define C3D_SHADERS
#define C3D_SHADER_FILE "examples/shaders/bands.inc"
#define C3D_LIGHT_CACHE_VERTS 2048
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#include "host.h"
#include <algorithm>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"Line %d: %s\n",__LINE__,#x); return 1; } } while (0)

int main(int argc, char** argv) {
    Host h(320,240);
    CHECK(argc == 2 && h.file(argv[1],kArena) && h.set(SetPack,kArena) == 3);
    State& s = state(h.memory.data());
    CHECK(!h.set(SetShader,Water));
    CHECK(h.set(SetMesh,2) && h.set(SetCacheLighting,0) == 1 && s.object[0].baked);
    CHECK(h.set(SetShader,Water) && !s.object[0].baked && !h.set(SetCacheLighting,0));
    CHECK(!h.set(SetReflection,500) && !core_get(h.memory.data(),13,0));
    CHECK(!h.set(SetShader,2) && !h.set(SetShader,17) && !h.set(SetShader,256));
    CHECK(!h.set(SetShaderSpeed,-1) && !h.set(SetShaderSpeed,16001));
    CHECK(!h.set(SetUniform,1001) && !h.set(SetUniform+1,0) && !h.set(SetUniform+2,2001));
    CHECK(!h.set(SetUniform+3,500) && !h.set(SetShaderColor,-1) && !h.set(SetShaderAccent,0x1000000));
    CHECK(h.set(SetSkyBottom,0xaaddff) && h.draw(0));
    const auto start = h.buffer[0];
    CHECK(core_get(h.memory.data(),12,0) > 0 && !s.dropped);
    CHECK(h.set(SetUniform+3,0) && h.draw(0) && h.buffer[1] != start);
    CHECK(h.set(SetUniform+3,1000) && h.draw(0) && h.buffer[0] == start);
    CHECK(h.draw(0) && h.buffer[1] == start);
    CHECK(h.draw(150) && h.buffer[0] != start);
    CHECK(h.set(SetShaderSpeed,0) && h.draw(100) && h.buffer[1] == h.buffer[0]);
    CHECK(h.set(SetShaderColor,0xff0000) && h.draw(0) && h.buffer[0] != h.buffer[1]);
    CHECK(h.set(SetFade,0) && h.draw(0));
    CHECK(std::all_of(h.buffer[1].begin(),h.buffer[1].end(),[](uint16_t c){return !c;}));
    CHECK(h.set(SetFade,256) && h.set(SetShader,Water) && h.draw(0) && h.buffer[0] == start);
    CHECK(h.set(SetShader,0) && !h.set(SetUniform,0) && h.draw(0));
    CHECK(!core_get(h.memory.data(),12,0) && h.buffer[1] != start);

    // Programa do app junto com a agua. O relogio e os uniformes sao locais.
    CHECK(h.set(SetShader,Water) && h.set(SetShaderSpeed,0));
    CHECK(h.set(SetMesh,0,1) && h.set(SetShader,16,1));
    CHECK(h.set(SetUniform,100,1) && h.set(SetUniform+1,3000,1));
    CHECK(h.set(SetShaderColor,0xff0000,1) && h.set(SetShaderAccent,0x00ff00,1));
    CHECK(h.draw(0) && h.buffer[0] != start && h.draw(130) && h.buffer[0] != h.buffer[1]);
    CHECK(s.object[0].shader.time == 0 && s.object[1].shader.time > 0);
    CHECK(h.set(SetMesh,-1,1) && h.draw(0) && h.buffer[0] == start);
    CHECK(h.set(SetMesh,0,1) && !s.object[1].shader.id);

    // Atributos negativos chegam ao fragmento. O z-buffer protege a frente.
    Tri t{};
    t.kind = ShaderKind+1;
    CHECK(h.set(SetShader,16,1) && h.set(SetUniform+1,1000,1));
    CHECK(h.set(SetShaderColor,0xff0000,1) && h.set(SetShaderAccent,0x00ff00,1));
    const uint32_t at[] = {100u<<14,uint32_t(-16384),65536,0};
    uint32_t row[] = {0,101u<<16};
    shaderRow(s,t,row,at,0,0,2,s.work[0]);
    CHECK(row[0] == (100u<<16 | 0xf800) && row[1] == (101u<<16));

    // Cruzar o plano proximo cria dois triangulos. Atributos nao sao cores.
    Projected v[3]{};
    project(s,v[0],{0,0.08f,0.2f});
    project(s,v[1],{-0.1f,-0.1f,1});
    project(s,v[2],{0.1f,-0.1f,1});
    const Projected* vertices[] = {v,v+1,v+2};
    const float attr[3][3] = {{-2,0,300},{-2,0,300},{-2,0,300}};
    Batch& batch = s.batch[0];
    batch.count = batch.refs = 0;
    clipTri(s,batch,vertices,attr,ShaderKind+1);
    CHECK(batch.count == 2);
    for (int i = 0; i < 2; ++i) {
        const Tri& tri = batch.tri[i];
        CHECK(tri.kind == ShaderKind+1 && tri.at[1] == -2*65536 && tri.at[3] == 300*65536);
    }
    return 0;
}
