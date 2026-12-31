#define C3D_TEXTURE_TRIS 8
#define C3D_MIPMAPS
#define C3D_ALPHA_TEXTURES
#define C3D_VERTEX_RGB
#define C3D_LIGHT_CACHE_VERTS 4
#include "host.h"

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "Line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(int argc, char** argv) {
    for (unsigned light = 0; light <= 65535; ++light) {
        for (unsigned v = 0; v <= 31; ++v) CHECK(modulate<31>(light,v) == light*v/31);
        for (unsigned v = 0; v <= 63; ++v) CHECK(modulate<63>(light,v) == light*v/63);
    }
    Host h(160,120);
    CHECK(argc == 2 && h.file(argv[1],kArena) && h.set(SetPack,kArena) == 5);
    CHECK(h.set(SetMesh,0));
    h.set(SetEyeY,0); h.set(SetEyeZ,0); h.set(SetAtY,1000); h.set(SetAtZ,0); h.set(SetFocal,500);
    auto stat = [&](int i) { return core_get(h.memory.data(),i,0); };
    auto pixel = [&](int x, int y) { return swap(h.buffer[(h.frame-1)&1][y*h.w+x]); };
    CHECK(texel(-16384,4,false) == 3 && texel(-16384,4,true) == 0);
    CHECK(texel(65536,3,false) == 0 && texel(65536,3,true) == 2);
    CHECK(h.draw(16) && stat(10) == 2 && !stat(11) && !stat(20));
    // U=0.5 lies at x=116, not at the affine midpoint x=80.
    CHECK((pixel(95,30) & 0xf800) && !(pixel(95,30) & 0x07ff));
    CHECK((pixel(130,30) & 0x07e0) && !(pixel(130,30) & 0xf81f));
    CHECK((pixel(95,90) & 31) && !(pixel(95,90) & 0xffe0));
    CHECK(pixel(130,90) == 0);
    const auto reference = h.buffer[0];
    CHECK(h.set(SetCacheLighting,0) == 1 && h.draw(16) && h.buffer[1] == reference);
    CHECK(h.set(SetTextures,0) && h.draw(16) && !stat(10) && h.buffer[0] != reference);
    CHECK(h.set(SetTextures,1) && h.draw(16) && h.buffer[1] == reference);
    // Exhaust only the mapping pool. Farther geometry must still pass the z test.
    for (int i = 1; i <= 2; ++i) {
        CHECK(h.set(SetMesh,1,i));
        h.set(SetXY,i*256*65536,i);
    }
    CHECK(h.draw(16) && stat(10) == 4 && stat(11) == 2 && stat(0) == 6 && !stat(2));
    CHECK(pixel(130,90) == 0 && !(pixel(95,30) & 0x07ff));
    h.set(SetMesh,-1,1); h.set(SetMesh,-1,2);
    h.set(SetFog,0xffffff); h.set(SetFogFar,500);
    CHECK(h.draw(16) && pixel(130,90) == 0xffff);
    h.set(SetFogFar,0);
    h.set(SetEyeY,800); h.set(SetAtZ,0);
    CHECK(h.draw(16) && stat(10) == 3 && !stat(11));
    CHECK((pixel(80,40) & 0xf800) && !(pixel(80,40) & 0x07ff));
    CHECK(h.draw(16,true) && h.buffer[0] == h.buffer[1]);
    // Dois texels por pixel. Deslocar meio pixel inverte o xadrez sem filtro.
    CHECK(h.set(SetMesh,2) && h.set(SetEyeY,0) && h.set(SetAtZ,0));
    for (int mip : {0,1}) {
        CHECK(h.set(SetMipmaps,mip) && h.set(SetXY,0) && h.draw(16));
        CHECK(stat(20) == unsigned(2*mip) && stat(10) == 2 && !stat(11));
        const auto before = h.buffer[(h.frame-1)&1];
        CHECK(h.set(SetXY,8) && h.draw(16));
        int changes = 0;
        for (int y = 48; y < 72; ++y) for (int x = 68; x < 92; ++x)
            changes += pixel(x,y) != swap(before[y*h.w+x]);
        CHECK(changes == (mip ? 0 : 24*24));
    }
    // A mesma parede a 2,5 / 5 / 10 / 20 m percorre os quatro niveis.
    for (int level = 0; level <= 3; ++level) {
        const int offset = (640 << level) - 5*256;
        CHECK(h.set(SetXY,offset*65536) && h.draw(16));
        CHECK(stat(20) == (level ? 2u : 0u) && stat(10) == 2);
        for (const auto& batch : state(h.memory.data()).batch)
            for (int j = 0; j < batch.mapped; ++j)
                CHECK(batch.mapping[j].image->width == (64 >> level));
    }
    CHECK(h.set(SetTextures,0) && h.draw(16) && !stat(20));
    // RGB e UV na mesma malha. A tinta vermelha cancela o verde e o azul.
    CHECK(h.set(SetMesh,3) && h.set(SetTextures,1) && h.draw(16,true));
    CHECK((pixel(95,30) & 0xf800) && pixel(130,30) == 0 && pixel(95,90) == 0);
    const auto tinted = h.buffer[(h.frame-1)&1];
    CHECK(h.set(SetCacheLighting,0) == 1 && h.draw(16,true));
    CHECK(h.buffer[(h.frame-1)&1] == tinted);
    // A transparent leaf must not write Z, even when the wall is submitted last.
    CHECK(h.set(SetMesh,4) && h.set(SetMesh,0,1) && h.set(SetXY,8*65536,1));
    CHECK(h.draw(16,true));
    CHECK((pixel(95,30)&0xf800) && !(pixel(95,30)&31));
    CHECK((pixel(130,30)&31) && !(pixel(130,30)&0x7e0));
    // Half coverage over the sky should leave exactly eight samples untouched.
    CHECK(h.set(SetMesh,-1,1) && h.draw(16,true));
    auto foreground = h.buffer[(h.frame-1)&1];
    CHECK(h.set(SetMesh,-1) && h.draw(16,true));
    int changed = 0;
    for (int y=80; y<84; ++y) for (int x=92; x<96; ++x)
        changed += foreground[y*h.w+x] != h.buffer[(h.frame-1)&1][y*h.w+x];
    CHECK(changed == 8);
    return 0;
}
