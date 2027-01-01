#include "examples/orbit/core.cpp"
#include <algorithm>
#include <cstdio>
#include <vector>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"Line %d: %s\n",__LINE__,#x); return 1; } } while (0)

int main(int argc, char** argv) {
    alignas(State) static unsigned char arena[512*1024];
    CHECK(argc == 2 && core_set(arena,SetReset,0) == kArena);
    auto* f = std::fopen(argv[1],"rb");
    CHECK(f && std::fread(arena+kArena,1,sizeof(arena)-kArena,f) && std::feof(f));
    std::fclose(f);
    auto* pack = reinterpret_cast<Pack*>(arena+kArena);
    const auto vertices = pack->mesh[0].verts;
    pack->mesh[0].verts = kVerts+1;
    CHECK(!core_set(arena,SetPack,kArena));
    pack->mesh[0].verts = vertices;
    CHECK(core_set(arena,SetPack,kArena) == 7);
    CHECK(core_set(arena,SetMesh,0) && core_set(arena,SetMesh|256,2));
    CHECK(!core_set(arena,SetReflectionMesh,7) && !core_set(arena,SetReflectionMesh|256,0));
    CHECK(core_set(arena,SetReflectionMesh,3) && core_set(arena,SetShader|256,Water));
    CHECK(core_set(arena,SetScale|256,4000) && core_set(arena,SetReflection|256,650));
    CHECK(core_set(arena,SetFocal,575) && core_set(arena,SetSkyBottom,0xb7e6f2));
    CHECK(core_set(arena,SetAmbient,0xffffff) && core_set(arena,SetAtZ,940));
    State& s = state(arena);
    std::vector<uint16_t> large(1025*600+1,0xdead), small(512*300);
    CelerScreen out{large.data(),1024,1024,600,3,0,nullptr,nullptr};
    CHECK(!core_frame(arena,0,&out));
    out.arg = 4; out.h = 599;
    CHECK(!core_frame(arena,0,&out));
    out.h = 600;
    for (int n : {2,4,8}) {
        CelerScreen ref{small.data(),1024/n,1024/n,600/n,0,2,nullptr,nullptr};
        CHECK(core_frame(arena,0,&ref) && s.mirror.tris && !s.dropped);
        const uint32_t xy = core_get(arena,7,0);
        const auto ray = core_get(arena,16 | (512/n)<<8 | (420/n)<<18,0);
        CHECK(xy != 0xffffffffu && ray != 0xffffffffu);
        for (int pad : {0,1}) {
            out.stride = 1024+pad; out.px = large.data()+pad; out.arg = n;
            out.flags = 2;
            CHECK(core_frame(arena,0,&out) & 8);
            CHECK(core_get(arena,7,0) == xy*n);
            CHECK(core_get(arena,16 | 512<<8 | 420<<18,0) == ray);
            for (int y = 0; y < 600; ++y) {
                for (int x = 0; x < 1024; ++x)
                    CHECK(out.px[y*out.stride+x] == small[(y/n)*ref.w+x/n]);
                if (pad) CHECK(out.px[y*out.stride+1024] == 0xdead);
            }
            std::fill(large.begin(),large.end(),0xdead);
        }
    }
    // 6x: recorte central de 16 pixels de cada lado, inclusive nos toques.
    const float focal = s.focal;
    CelerScreen ref{small.data(),176,176,100,0,2,nullptr,nullptr};
    s.focal = (focal*(1024.0f/6))/176;
    CHECK(core_frame(arena,0,&ref));
    const uint32_t ray6 = core_get(arena,16 | 88<<8 | 70<<18,0);
    const uint32_t xy6 = core_get(arena,7,0);
    s.focal = focal;
    for (int pad : {0,1}) {
        out.arg = 6; out.stride = 1024+pad; out.px = large.data()+pad;
        CHECK(core_frame(arena,0,&out) & 8);
        CHECK(s.w == 176 && s.h == 100 && s.trimX == 16);
        CHECK(core_get(arena,7,0) == xy6*6-16);
        CHECK(core_get(arena,16 | 512<<8 | 420<<18,0) == ray6);
        for (int y = 0; y < 600; ++y) {
            for (int x = 0; x < 1024; ++x)
                CHECK(out.px[y*out.stride+x] == small[(y/6)*ref.w+(x+16)/6]);
            if (pad) CHECK(out.px[y*out.stride+1024] == 0xdead);
        }
        std::fill(large.begin(),large.end(),0xdead);
    }
    // Todas as fases de recorte, inclusive uma faixa de apenas um bloco.
    uint32_t pixels[176];
    for (int i = 0; i < 176; ++i) pixels[i] = i+1;
    // Compare every aligned dirty span, including both cropped ends. Retained
    // pixels outside the span and the guard words must survive the fast path.
    alignas(16) uint32_t scratch[528+4];
    std::fill_n(scratch,532,0xdeadbeef);
    for (int first=0; first<176; first+=8) {
        for (int end=first+8; end<=176; end+=8) {
            std::vector<uint16_t> rows(1024*6,0xdead);
            expandSixLine(pixels,rows.data(),1024,first,end,1024,16,scratch,false);
            for (int x=0; x<1024; ++x) {
                const int i=(x+16)/6;
                for (int y=0; y<6; ++y)
                    CHECK(rows[1024*y+x] == (i<first || i>=end ? 0xdead : swap(uint16_t(pixels[i]))));
            }
            for (int i=528;i<532;++i) CHECK(scratch[i]==0xdeadbeef);
        }
    }
    for (int width = 16; width <= 1024; width += 16) {
        const int internal = ((width+47)/48)*8;
        const int trim = (internal*6-width)/2;
        std::vector<uint16_t> rows((width+2)*6,0xdead);
        for (int j = 0; j < internal; j += 8)
            expandSix(pixels,rows.data()+1,width+2,j,j+8,width,trim);
        for (int y = 0; y < 6; ++y) {
            auto* row = rows.data()+y*(width+2);
            CHECK(row[0] == 0xdead && row[width+1] == 0xdead);
            for (int x = 0; x < width; ++x)
                CHECK(row[1+x] == swap(uint16_t(pixels[(x+trim)/6])));
        }
    }
    // Comparar os dois buffers retidos com um redesenho forcado da mesma pose.
    const int lod = 5 | (28<<12) | (3<<24);
    CHECK(!core_set(arena,SetLod,5) && !core_set(arena,SetLod,lod+2));
    CHECK(!core_set(arena,SetLod,lod-5) && !core_set(arena,SetLod|256,lod));
    CHECK(core_set(arena,SetLod,lod) && core_set(arena,SetClip,0));
    CHECK(core_set(arena,SetEyeZ,940) && core_set(arena,SetAtZ,940));
    std::vector<uint16_t> back[2] = {large, large};
    out.arg = 4; out.stride = 1024;
    for (int frame = 0; frame < 16; ++frame) {
        // A 5 m (29,44 px/m) manter a escolha anterior nas duas direcoes.
        const int distance[] = {4000,5000,6000,5000};
        CHECK(core_set(arena,SetEyeY,-distance[frame%4]) && core_set(arena,SetAtZ,940));
        CHECK(core_set(arena,SetXY,frame*8-64));
        if (frame == 6) CHECK(core_set(arena,SetRipple|256,80<<24));
        out.px = back[frame&1].data();
        out.flags = CELER_SCREEN_SWAP | (frame < 2 ? 0 : CELER_SCREEN_RETAINED);
        const auto flags = core_frame(arena,22,&out);
        CHECK((flags & 5) == 5 && bool(flags & 8) == (frame < 2));
        const bool reduced = frame%4 >= 2;
        CHECK(core_get(arena,17,0) == unsigned(reduced));
        CHECK(core_get(arena,18,0) == (reduced ? 55u : 0u));
        CHECK(core_get(arena,9,0) == unsigned(frame+1)*22 && s.mirror.tris && !s.dropped);
        // Sem SWAP a referencia usa o mesmo slot e nao altera o outro.
        out.px = large.data(); out.flags = 2;
        CHECK(core_frame(arena,0,&out) & 8);
        CHECK(back[frame&1] == large);
    }
    CHECK(core_set(arena,SetLod,-1) && core_frame(arena,0,&out) && !s.lodCount);
    CHECK(core_set(arena,SetLod,lod) && core_set(arena,SetScale,500));
    CHECK(core_frame(arena,0,&out) && s.lodCount == 1);
    CHECK(core_set(arena,SetReflectionMesh,-1));
    CHECK(core_set(arena,SetReflectionMesh,3) && core_set(arena,SetMesh,1));
    CHECK(s.object[0].reflectionMesh == -1 && s.object[0].lodMesh == -1 && !s.object[0].reduced);
    // Com a camera horizontal, U avanca mais devagar nas linhas distantes.
    Work::Scan near{}, far{};
    CHECK(waterLine(s,1,140,near) && waterLine(s,1,105,far));
    CHECK(near.du > 0 && near.du < far.du && !near.dv && !far.dv);
    CHECK(!waterLine(s,1,40,near)); // Acima do horizonte.
    const uint32_t hit = core_get(arena,16 | (128*4)<<8 | (105*4)<<18,0);
    CHECK(hit != 0xffffffffu);
    const float worldX = float(int(hit&32767)-16384)/512;
    CHECK(size(float(int32_t(far.u+128*far.du))/(65536*38)-worldX) < 0.002f);

    // O filho segue a escala do pai mesmo quando ele nao e desenhado.
    CHECK(core_set(arena,SetMesh|512,0) && core_set(arena,SetParent|512,0));
    CHECK(core_set(arena,SetLod|512,lod) && core_set(arena,SetOnly,2));
    CHECK(core_set(arena,SetScale,500) && core_frame(arena,0,&out));
    CHECK(s.lodCount == 1 && !s.culled);
    CHECK(core_set(arena,SetScale,2000) && core_frame(arena,0,&out));
    CHECK(!s.lodCount && s.visible && !s.culled);
    CHECK(core_set(arena,SetXY,30*256) && core_frame(arena,0,&out));
    CHECK(core_get(arena,19,0) == 1 && !s.visible && !s.savedFaces);
    // Conferir o orcamento do pacote compacto nos extremos da camera.
    CHECK(core_set(arena,SetOnly,-1));
    for (int i = 0; i < 4; ++i) {
        const int slot = i<<8;
        CHECK(core_set(arena,SetMesh|slot,i%2));
        const int x = toInt(384*cosine(i*16384)), y = toInt(384*sine(i*16384));
        CHECK(core_set(arena,SetXY|slot,int32_t(uint16_t(x) | (uint32_t(y)<<16))));
        CHECK(core_set(arena,SetLod|slot,lod+i%2) && core_set(arena,SetClip|slot,0));
        CHECK(core_set(arena,SetReflectionMesh|slot,3+i%2));
        CHECK(core_set(arena,SetShadow|slot,450) && core_set(arena,SetYaw|slot,(i+1)*16384));
    }
    CHECK(core_set(arena,SetMesh|1024,2) && core_set(arena,SetShader|1024,Water));
    CHECK(core_set(arena,SetScale|1024,4000) && core_set(arena,SetZ|1024,75));
    CHECK(core_set(arena,SetReflection|1024,650));
    for (int scale : {4,6,8}) for (int distance : {2600,5100,9000}) for (int pitch : {6,19,45,85}) {
        out.arg = scale;
        const int angle = pitch*65536/360;
        for (int yaw = 0; yaw < 65536; yaw += 2048) {
            const float radius = distance*cosine(angle);
            CHECK(core_set(arena,SetEyeX,toInt(radius*cosine(yaw))));
            CHECK(core_set(arena,SetEyeY,toInt(radius*sine(yaw))));
            CHECK(core_set(arena,SetEyeZ,940+toInt(distance*sine(angle))));
            CHECK(core_set(arena,SetAtZ,940) && core_frame(arena,22,&out));
            CHECK(!s.dropped && !s.mirror.dropped && !core_get(arena,11,0));
        }
    }
    // Ao trocar a escala, cada buffer retido recebe uma pintura completa.
    for (int scale : {4,6,8,6,4}) for (int i = 0; i < 6; ++i) {
        out.arg = scale;
        out.px = back[i&1].data();
        out.flags = CELER_SCREEN_SWAP | CELER_SCREEN_RETAINED;
        CHECK(bool(core_frame(arena,0,&out) & 8) == (i < 2));
        if (i) CHECK(back[0] == back[1]);
    }
    // A margem da esfera acompanha a abertura da camera e o recorte do fundo.
    Room room{}; View view{};
    room.h = 600; s.room = &room; s.view = &view;
    s.w = 256; s.h = 150; s.zoom = 64; s.cropY = 400;
    const Frustum bounds(s);
    CHECK(!bounds.outside({0,-3,1},0.1f) && bounds.outside({0,0,1},0.1f));
    CHECK(!bounds.outside({3.8f,-3,1},1) && bounds.outside({4.5f,-3,1},1));
    CHECK(bounds.outside({0,0,-2},1));
    return 0;
}
