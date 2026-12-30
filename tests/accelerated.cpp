// Replay the same static triangle through the portable and VID1 paths.
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#define C3D_STRIP_HEIGHT 4
#define C3D_SCALE_OFFSET (1024u * 1024u)
#define C3D_LIGHT_CACHE_VERTS 3
#define C3D_VERTEX_RGB
#include "host.h"

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "Failed line %d: %s\n", __LINE__, #x); return 1; } } while (0)

struct Scene {
    Pack pack;
    Bone root;
    Vertex v[3];
    uint8_t rgb[9];
    Face face;
};

struct Target {
    alignas(64) Work work[2];
    bool accept;
    CelerVideoOp last;
};
static void* reserve(void* ctx, uint32_t bytes) {
    auto& t = *static_cast<Target*>(ctx);
    return bytes == sizeof(t.work) ? t.work : nullptr;
}
static int submit(void* ctx, const CelerVideoOp* op) {
    auto& t = *static_cast<Target*>(ctx);
    t.last = *op;
    return t.accept;
}

int main() {
    Host h(160,120);
    Scene scene{{kPackMagic,1,{{1,3,1,0,offsetof(Scene,root),offsetof(Scene,v),
        offsetof(Scene,face),0,3,1,2}}}, {-1,0,0,0},
        {{-1400,0,100,0,-127,0,0,{}},{1400,0,100,0,-127,0,0,{}},{0,0,3400,0,-127,0,0,{}}},
        {255,100,10,100,255,10,10,100,255}, {0,1,2,0,0,0,FaceDouble|FaceVertexRGB}};
    std::memcpy(h.at(kArena),&scene,sizeof(scene));
    CHECK(h.set(SetPack,kArena) && h.set(SetMesh,0));
    auto& s = state(h.memory.data());
    Lit cache[3];
    CHECK(!cacheLighting(s,0,cache,sizeof(cache)-1));
    CHECK(h.draw(16,true) && s.visible == 1);
    const auto reference = h.buffer[0];
    CHECK(cacheLighting(s,0,cache,sizeof(cache)) == sizeof(cache));
    CHECK(h.draw(16,true) && reference == h.buffer[1]);
    CHECK(h.set(SetCacheLighting,0) == 1);
    h.set(SetEyeX,100);
    CHECK(core_get(h.memory.data(),8,0) == 1);
    h.set(SetLightY,-2000);
    h.set(SetLightColor,0xffffcc);
    h.set(SetDirectionY,1000000);
    h.set(SetConeOuter,700000);
    h.set(SetConeInner,900000);
    for (int kind : {DirectionalLight,SpotLight,PointLight}) {
        CHECK(h.set(SetLightKind,kind) && !s.object[0].baked);
        CHECK(h.draw(16,true) && h.set(SetCacheLighting,0) == 1);
        CHECK(h.draw(16,true) && h.buffer[0] == h.buffer[1]);
    }
    h.set(SetConeOuter,800000);
    CHECK(!s.object[0].baked);
    h.set(SetLightColor,0);
    for (int op : {SetAmbient,SetLightColor,SetTint,SetFade,SetYaw,SetScale,SetFogFar}) {
        CHECK(cacheLighting(s,0,cache,sizeof(cache)));
        h.set(op,1000);
        CHECK(!s.object[0].baked);
    }
    CHECK(!cacheLighting(s,0,cache,sizeof(cache)));
    h.set(SetFogFar,0);
    h.set(SetMesh,0);
    h.set(SetFade,256);
    h.set(SetAmbient,0xffffff);
    Target t{};
    CelerVideoExt ext{{sizeof(ext),CELER_VIDEO_SCALE2,&t,submit,0,120},Host::capacity,reserve};
    CelerScreen screen{h.buffer[0].data(),160,160,120,1,CELER_SCREEN_VIDEO,nullptr,&ext};
    auto frame = [&] { return core_frame(h.memory.data(),16,&screen); };
    CHECK((frame() & 80) == 16 && s.w == 80 && ext.base.rowCount == 120);
    const auto* src = reinterpret_cast<uint16_t*>(h.at(C3D_SCALE_OFFSET));
    CHECK(t.last.srcStride == 96 && t.last.srcW == 80 && t.last.srcH == 60);
    for (int y = 0; y < 120; ++y) for (int x = 0; x < 160; ++x)
        CHECK(screen.px[y*160+x] == src[(y/2)*96+x/2]);
    t.accept = true;
    CHECK((frame() & 80) == 80 && !ext.base.rowCount);
    const auto plane = [&](int x, int y) {
        return core_get(h.memory.data(),16 | x<<8 | y<<18,0);
    };
    CHECK(plane(80,60) != 0xffffffffu && plane(80,60) == plane(81,61));
    CHECK(plane(160,60) == 0xffffffffu && plane(80,120) == 0xffffffffu);
    CHECK(t.last.op == CELER_VIDEO_SCALE2 && t.last.srcOffset == C3D_SCALE_OFFSET);
    ext.scratchSize = C3D_SCALE_OFFSET + 96*60*2 - 1;
    CHECK((frame() & 80) == 16 && s.w == 160 && ext.base.rowCount == 120);
    // A VID1 provider may only offer word alignment. Use the local strips.
    const auto aligned = h.buffer[0];
    ext.work = [](void* ctx, uint32_t) -> void* {
        return static_cast<unsigned char*>(ctx) + 4;
    };
    CHECK((frame() & 81) == 1 && h.buffer[0] == aligned);
    ext.work = reserve;
    ext.base.size = sizeof(CelerVideo);
    CHECK((frame() & 80) == 0 && s.w == 160);
    // Replay subrectangles as nearest-neighbour copies to check coverage.
    // Both alternating targets must match the persistent reduced image.
    std::vector<uint16_t> back[2];
    for (auto& b : back) b.assign(512*320,0x1234);
    screen.w = screen.stride = 512;
    screen.h = 320;
    ext.base.size = sizeof(ext);
    ext.scratchSize = Host::capacity;
    bool cropped = false;
    for (int i = 0; i < 9; ++i) {
        screen.px = back[i&1].data();
        screen.flags = CELER_SCREEN_VIDEO | CELER_SCREEN_SWAP | (i >= 2 ? CELER_SCREEN_RETAINED : 0);
        h.set(SetXY,(i-3)*75 & 65535);
        if (i == 6) h.set(SetMesh,-1);
        t.last = {};
        CHECK(frame() & 64);
        const auto& op = t.last;
        if (op.w) {
            cropped |= op.w < 512 || op.h < 320;
            CHECK(op.x+op.w <= 512 && op.y+op.h <= 320 && op.srcStride == 256);
            const auto* sub = reinterpret_cast<uint16_t*>(h.at(op.srcOffset));
            for (int y = 0; y < op.h; ++y) for (int x = 0; x < op.w; ++x)
                screen.px[(op.y+y)*512+op.x+x] = sub[(y/2)*256+x/2];
        }
        for (int y = 0; y < 320; ++y) for (int x = 0; x < 512; ++x)
            CHECK(screen.px[y*512+x] == src[(y/2)*256+x/2]);
    }
    CHECK(cropped);
    return 0;
}
