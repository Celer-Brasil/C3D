#include <algorithm>
#include <cstdio>
#include "ordered.h"

using namespace c3d::ordered;
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "Failed line %d: %s\n", __LINE__, #x); return 1; } } while (0)

struct Scene {
    bool ppa = false;
    int offset = 0;
    bool overflow = false;
    void paint(Geometry& g, bool front) const {
        g.begin(96,48);
        if (!front) {
            g.rect(0,0,96,48,0x001f);
            const Geometry::Column row[] = {
                {-4,0,0x07e0,0xf800}, {32,40,0x1234,0x5678}, {92,98,0,0}};
            g.ribbon(0,40,row);
            // Shared row, with one degenerate face and clipping on both sides.
            static constexpr Geometry::Column bank[] = {
                {0,0,0xff00,0x07ff}, {24,24,0x07ff,0x07ff}, {24,32,0,0}};
            g.ribbonRef(40,48,bank,offset-4);
            g.ribbonRef(40,48,bank,96); // outside
            g.rect(31,41,3,6,0xabcd);
        } else {
            // One real face and one degenerate face.
            g.tri({offset,2},{offset+10,15},{offset-5,17},0xffff);
            g.tri({2,2},{3,3},{4,4},0xff00);
            if (overflow) for (int i=0; i<Geometry::maxPrims; ++i) g.rect(0,0,96,48,0xf00f);
        }
        g.finish();
    }
};

int main() {
    // The prepared count excludes collapsed faces. Clipped instances
    // must count the surviving cells again, without copying the row.
    static Geometry g;
    Geometry::PreparedRibbon<4> band;
    band.row[0] = {0,0,1,2};
    band.row[1] = {12,12,3,4};
    band.row[2] = {12,16,5,6};
    band.row[3] = {40,40,0,0};
    band.prepare();
    for (int dx : {-40,-16,0,50,84,96}) {
        g.begin(96,48);
        g.ribbonRef(0,20,band,dx);
        const auto count = g.triangles;
        CHECK(!g.used && !g.dropped);
        g.begin(96,48);
        g.ribbonRef(0,20,band.row,dx);
        CHECK(count == g.triangles);
        CHECK(count == (dx == -40 || dx == 96 ? 0u : dx == -16 || dx == 84 ? 2u : 5u));
    }
    band.row[2].upper = 14;
    band.prepare();
    g.begin(96,48);
    g.ribbonRef(0,20,band,0);
    CHECK(g.triangles == 6);
    using Engine = Renderer<96,48>;
    alignas(64) static uint8_t scratch[Engine::bytes];
    alignas(64) static Raster::Work ram[2*Geometry::strip];
    uint16_t images[2][96*48]{}, reference[96*48]{};
    Engine engine, full;
    CelerVideoExt video{{sizeof(CelerVideoExt),0,nullptr,nullptr,0,48},sizeof(scratch),
        [](void*, uint32_t bytes) -> void* { return bytes == sizeof(ram) ? ram : nullptr; }};
    CelerScreen screen{images[0],96,96,48,0,CELER_SCREEN_VIDEO|CELER_SCREEN_SWAP,nullptr,&video};
    Scene scene;
    for (int i=0; i<24; ++i) {
        scene.offset = i*3;
        screen.px = images[i%2];
        if (i==2) screen.flags |= CELER_SCREEN_RETAINED;
        const auto stats = engine.render(scratch,&screen,scene,Direct,0,0);
        CHECK(!stats.dropped && stats.triangles == 8 && stats.sram && stats.reuse == (i>=2));
        const auto* back = reinterpret_cast<const Geometry*>(scratch+Engine::listOffset);
        CHECK(back->used == 3);
        auto scalar = screen;
        scalar.px = reference;
        const auto check = full.render(scratch,&scalar,scene,Single,0,0);
        CHECK(check.triangles == stats.triangles && std::equal(reference,reference+96*48,screen.px));
        CHECK(reference[40*96+scene.offset] == swap565(0xff00));
        CHECK(reference[42*96+32] == swap565(0xabcd));
        CHECK(reference[8] == swap565(0x07e0) && reference[39*96+15] == swap565(0xf800));
    }
    scene.overflow = true;
    CHECK(engine.render(scratch,&screen,scene,Direct,0,0).dropped);
    scene.overflow = false;
    CHECK(!engine.render(scratch,&screen,scene,Direct,0,0).reuse);
    --video.scratchSize;
    CHECK(!engine.render(scratch,&screen,scene,Direct,0,0).triangles);
    // Dense scanlines and recovery after exceeding the history capacity.
    uint16_t pixels[256]{};
    CelerScreen target{pixels,256,256,1,0,0,nullptr,nullptr};
    Raster line{&target,0,1,false};
    Raster::Row history{};
    line.rows = &history;
    line.work = ram;
    for (unsigned n : {160u,222u,256u,200u,200u}) {
        line.begin(0);
        for (unsigned i=0; i<n; ++i)
            line.span(0,i,i+1,uint16_t(1+(i&1)));
        if (n < 256) line.span(0,n,256,2);
        line.flush(0);
        CHECK(bool(history.overflow) == (n > Raster::maxSpans));
        for (unsigned i=0; i<256; ++i)
            CHECK(pixels[i] == swap565(i<n ? 1+(i&1) : 2));
        line.retained = true;
    }
    // Both ends of a 1024-pixel strip. Covering column 31 must not
    // hide the first column, or the open interval between the two.
    static uint16_t wide[1024*8]{};
    CelerScreen panel{wide,1024,1024,8,0,0,nullptr,nullptr};
    Raster strip{&panel,0,8,false};
    Raster::Row scan[8]{};
    strip.work = ram;
    strip.rows = scan;
    for (int y=0; y<8; ++y) strip.begin(y);
    g.begin(1024,8);
    g.rect(0,0,1024,8,0x001f);
    g.rect(0,0,32,8,0x07e0);
    g.rect(992,0,32,8,0xf800);
    g.finish();
    strip.drawFront(g.prims,g.refs,g.first[1]);
    CHECK(strip.closed == ~0u);
    for (int y=0; y<8; ++y) strip.flush(y);
    for (int x=0; x<1024; ++x)
        CHECK(wide[x] == swap565(x<32 ? 0x07e0 : x>=992 ? 0xf800 : 0x001f));
    return 0;
}
