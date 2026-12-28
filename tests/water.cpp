#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#define C3D_SHADERS
#define C3D_REFLECTIONS
#define C3D_SKY_HORIZON
#define C3D_STRIP_HEIGHT 4
#include "host.h"

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"Line %d: %s\n",__LINE__,#x); return 1; } } while (0)

int main(int argc, char** argv) {
    Host h(320,241);
    CHECK(argc == 2 && h.file(argv[1],kArena) && h.set(SetPack,kArena) == 3);
    State& s = state(h.memory.data());
    auto pixels = [&]() -> const auto& { return h.buffer[(h.frame-1)&1]; };
    auto plane = [&](int x, int y, int z) {
        return core_get(h.memory.data(),16 | (x<<8) | (y<<18),z);
    };
    CHECK(plane(160,120,0) == 0xffffffffu);
    CHECK(h.set(SetMesh,0) && !h.set(SetReflection,500) && !h.set(SetRipple,80<<24));
    CHECK(h.set(SetMesh,2,1) && h.set(SetShader,Water,1));
    CHECK(!h.set(SetReflection,1001,1) && !h.set(SetReflection,-1,1));
    CHECK(h.set(SetAtZ,0) && h.set(SetAmbient,0xffffff) && h.draw(0));
    const auto plain = pixels();
    const auto target = plane(160,120,0);
    CHECK(target != 0xffffffffu && size(float(int(target&32767)-16384)) < 6 && target>>15 == 16384);
    CHECK(plane(320,120,0) == 0xffffffffu && plane(160,120,3000) == 0xffffffffu);
    CHECK(h.set(SetReflection,650,1) && h.draw(0) && pixels() != plain);
    CHECK(s.mirror.tris && !s.mirror.dropped && !s.mirror.capturing);
    CHECK(s.w == 320 && s.h == 241 && plane(160,120,0) == target);
    const auto reflected = pixels();
    CHECK(h.draw(0) && pixels() == reflected);
    CHECK(h.set(SetReflection,0,1) && h.draw(0) && pixels() == plain);
    CHECK(!s.mirror.tris && h.set(SetReflection,650,1));
    CHECK(h.set(SetZ,-2000) && h.draw(0) && !s.mirror.tris);
    CHECK(h.set(SetZ,0) && h.draw(0) && pixels() == reflected);
    CHECK(h.set(SetVisibleMask,1) && h.draw(0) && !s.mirror.tris);
    CHECK(h.set(SetVisibleMask,3) && h.draw(0) && pixels() == reflected && s.mirror.tris);
    CHECK(h.set(SetVisibleMask,0) && h.draw(0) && !s.shownCount && !s.mirror.tris);
    CHECK(h.set(SetOnly,1) && h.draw(0) && !s.mirror.tris);
    CHECK(h.set(SetOnly,-1) && h.set(SetUniform+3,0,1) && h.draw(0));
    const auto fast = pixels();
    CHECK(h.set(SetReflection,0,1) && h.draw(0) && pixels() != fast);

    // Impactos em metros, tempo independente do clipe, pausa e expiracao.
    CHECK(!h.set(SetRipple,0,1));
    CHECK(h.set(SetRipple,int32_t(0x80000fc0u),1));
    CHECK(s.hits[0].x == -1 && s.hits[0].y == 0 && size(s.hits[0].height-0.128f)<0.0001f);
    CHECK(h.draw(100));
    const auto disturbed = pixels();
    CHECK(h.set(SetShaderSpeed,0,1) && h.draw(200) && pixels() == disturbed);
    CHECK(h.set(SetShaderSpeed,1000,1) && h.draw(200) && pixels() != disturbed);
    for (int i = 0; i < 9; ++i) CHECK(h.draw(200));
    CHECK(s.hits[0].slot < 0);
    CHECK(h.set(SetReflection,500,1) && h.set(SetRipple,80<<24,1));
    CHECK(h.set(SetMesh,-1,1) && s.mirror.slot < 0 && s.hits[0].slot < 0);
    CHECK(h.set(SetMesh,2,1) && h.set(SetShader,Water,1) && h.draw(0) && !s.mirror.tris);
    CHECK(h.set(SetReflection,500,1) && h.set(SetRipple,80<<24,1));
    CHECK(h.set(SetShader,0,1) && s.mirror.slot < 0 && s.hits[0].slot < 0);
    CHECK(h.set(SetSkyTop,0xff0000) && h.set(SetSkyBottom,0x0000ff));
    CHECK(h.set(SetEyeZ,12000) && h.set(SetAtZ,0) && h.draw(0));
    CHECK(s.sky[0] == pack565(0,0,255));
    return 0;
}
