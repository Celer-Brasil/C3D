// Check bin trimming against the actual fixed-point scan converter.
#define C3D_FAST_PAINT
#define C3D_RETAIN_STRIPS
#define C3D_PIXEL_SCALE
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#include "../engine.cpp"
#include <algorithm>
#include <cstdio>
#include <random>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "Failed line %d: %s\n", __LINE__, #x); return 1; } } while (0)

// Reference implementation of the integer column convention in draw().
static bool covered(const Tri& t, int width, int y) {
    auto column = [&](int k, int origin) {
        uint32_t x = uint32_t(t.edge[k]) + uint32_t(t.slope[k]) * uint32_t(y - origin);
        return int32_t(x + 65535u) >> 16;
    };
    const int a = column(0, t.y0);
    const int b = y < t.y1 ? column(1, t.y0) : column(2, t.y1);
    return std::max(std::min(a,b),0) < std::min(std::max(a,b),width);
}

int main() {
    static State s{};
    s.w = 512;
    s.h = 300;
    s.pixelScale = 2;
    std::mt19937 rng(123);
    auto& b = s.batch[0];
    const float rgb[3][3] = {{24, 48, 200}, {130, 128, 247}, {31, 9, 100}};
    int skipped = 0, accepted = 0;
    for (int i = 0; i < 20000; ++i) {
        Projected p[3]{};
        const Projected* vertices[] = {p, p+1, p+2};
        for (auto& q : p) {
            q.x = int(rng()%15000) - 7200 + .5f;
            q.y = int(rng()%900) - 300 + .5f;
            q.z = 1000;
        }
        if (i % 3 == 0) p[1].x = float(rng()%512) + .5f;
        if (i % 5 == 0) p[1].y = p[0].y + .001f;
        if (i % 7 == 0) p[2].y = p[0].y;
        b.count = b.dropped = b.refs = 0;
        b.bounds[0] = {};
        for (auto& v : b.first) v = 0;
        addTri(s, b, vertices, rgb, Solid);
        CHECK(!b.dropped);
        if (!b.count) continue;
        ++accepted;
        const auto& t = b.tri[0];
        const int lo = b.rows[0] >> 16, hi = b.rows[0] & 65535;
        CHECK(0 <= lo && lo < hi && hi <= s.h);
        CHECK(b.bounds[0].top == lo / kStrip && b.bounds[0].end == (hi - 1) / kStrip + 1);
        CHECK(b.refs == unsigned(b.bounds[0].end - b.bounds[0].top));
        bin(s);
        CHECK(s.first[(s.h+kStrip-1)/kStrip] == b.refs);
        for (int y = std::max(0, int(t.y0)); y < std::min(s.h, int(t.y2)); ++y) {
            const int strip = y / kStrip;
            if (s.first[strip] != s.first[strip+1]) {
                CHECK(s.ref[s.first[strip]] == 0);
                continue;
            }
            CHECK(!covered(t, s.w, y));
            ++skipped;
        }
    }
    CHECK(accepted > 4000 && skipped > 10000);
    // One fixed-point unit decides which side owns each boundary.
    Tri t{};
    t.y1 = kStrip;
    t.edge[0] = -1;
    CHECK(outsideStrip(t,s.w,0,kStrip-1));
    t.edge[1] = 1;
    CHECK(!outsideStrip(t,s.w,0,kStrip-1));
    t.edge[0] = t.edge[1] = (s.w-1)*65536 + 1;
    CHECK(outsideStrip(t,s.w,0,kStrip-1));
    --t.edge[1];
    CHECK(!outsideStrip(t,s.w,0,kStrip-1));
    t.edge[1] = t.edge[0];
    t.slope[1] = INT32_MAX;
    CHECK(!outsideStrip(t,s.w,0,kStrip-1));
    t.slope[1] = 0;
    t.y1 = 1;
    CHECK(!outsideStrip(t,s.w,0,kStrip-1));
    // Compare the packed depth test with a separate 16-bit Z comparison.
    // Exercise ties with arbitrary old colors, and wrap the depth gradient.
    static Work work{};
    auto& span = b.tri[0];
    span = {};
    span.kind = Solid;
    span.y1 = span.y2 = 1;
    span.edge[1] = s.w << 16;
    for (int i = 0; i < 100; ++i) {
        uint32_t expected[512];
        uint32_t z = rng(), dz = rng() | 1u;
        span.at[0] = int32_t(z);
        span.dx[0] = int32_t(dz);
        for (int x = 0; x < s.w; ++x, z += dz) {
            const uint32_t depth = (z >> 14) & 65535;
            const uint32_t old = x % 3 ? rng() : (depth << 16) | (rng() & 65535);
            work.px[0][x] = old;
            expected[x] = depth >= (old >> 16) ? depth << 16 : old;
        }
        draw(s, work, b, 0, 0, 1);
        for (int x = 0; x < s.w; ++x) CHECK(work.px[0][x] == expected[x]);
    }
    std::printf("strip=%d triangles=%d skipped rows=%d\n", kStrip, accepted, skipped);
}
