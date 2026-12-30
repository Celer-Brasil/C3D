// Compare the dense foliage caches in the actual strip renderer.
#define C3D_DENSE_SWAY
#define C3D_SWAY
#define C3D_PIXEL_SCALE
#define C3D_OCEAN
#define C3D_ATMOSPHERE
#define C3D_MAX_TRIANGLES 5000
#define C3D_STRIP_HEIGHT 4
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#include "../engine.cpp"
#include <cstdio>
#include <cstring>
#include <initializer_list>
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "line %d: %s\n", __LINE__, #x); return 1; } } while (0)

struct Scene {
    Pack pack;
    Vertex vertices[3];
    Face faces[1600];
};

int main() {
    // Both workers must be able to use aligned SIMD loads in the Atol profile.
    static_assert(alignof(Work) >= 16 && offsetof(Work,px)%16 == 0);
    static_assert(sizeof(Work[2]) <= 65536);
    static Scene scene{};
    scene.pack = {kPackMagic,1,{{1,3,3,0,0,offsetof(Scene,vertices),
                              offsetof(Scene,faces),0,3,3,4}}};
    scene.vertices[0].x = -4800;
    scene.vertices[1].x = 5300;
    scene.vertices[1].y = 400;
    scene.vertices[0].z = scene.vertices[1].z = -1800;
    scene.vertices[2].z = 1800;
    for (auto& f : scene.faces) f = {0,1,2,255,0,0,FaceDouble|FaceGlow};
    scene.faces[1].g = 255;
    scene.faces[2].b8 = 255;
    static State samples{}, runs{};
    static uint16_t pixels[2][128*64];
    CelerScreen screens[2]{};
    for (int i=0; i<2; ++i) {
        State& s = i ? runs : samples;
        s.w=64; s.h=32; s.fade=256; s.gamma[255]=1; s.pixelScale=2;
        s.fwd={0,1,0}; s.right={1,0,0}; s.up={0,0,1}; s.zoom=32;
        s.pack=&scene.pack;
        s.sway.follow=-1;
        s.sway.mask=1u<<23;
        s.joint[23][0]=euler(0,0,0,{0,2,0});
        screens[i]={pixels[i],128,128,64,2,2,nullptr,nullptr};
        s.screen=&screens[i];
        for (auto& mask : s.dirty) mask=255;
        CHECK(projectSway(s,i ? SwayCache::Runs : SwayCache::Samples));
        CHECK(s.sway.sampled == !i && s.sway.linear && s.sway.count == 3);
    }
    // Equal depth, changes in LOD, both viewport edges and all wind offsets.
    for (int limit=0; limit<=3; ++limit) for (int dx=-4; dx<=4; ++dx) {
        for (auto* s : {&samples,&runs}) {
            s->sway.shift[23]=dx;
            s->sway.limit=limit;
            int painted=0;
            for (int row=0; row<8; ++row) {
                paint(*s,s->work[row&1],row,false);
                painted+=s->sway.painted[row];
            }
            CHECK(painted==limit);
        }
        CHECK(!std::memcmp(pixels[0],pixels[1],sizeof(pixels[0])));
        CHECK(bool(pixels[0][32*128+64]) == (limit!=0));
    }
    // Run out of pixel records, then also out of spans. Never truncate a face.
    auto& m=scene.pack.mesh[0];
    m.faces=m.splitFace=100;
    CHECK(projectSway(samples) && !samples.sway.sampled && samples.sway.linear && samples.sway.count==100);
    m.faces=m.splitFace=1600;
    CHECK(projectSway(samples) && !samples.sway.linear && samples.sway.count==1600);
}
