// Compiled against the actual light tables emitted by the APP1 exporter.
#include <cassert>
#include <cmath>
#include "model.inc"
#define C3D_RETAIN_STRIPS
#define C3D_DECALS 2
#include "../engine.cpp"

int main() {
    using namespace c3d;
    Vec ray{};
    const auto& spot = sceneLights[0];
    assert(spot.incident({0,0,0}, ray) > 0 && ray.z > 0.99f);
    assert(!spot.incident({0,0,-2}, ray)); // exact end of range
    assert(!spot.incident({0,0,-3}, ray));
    assert(!spot.incident({0,0,3}, ray));
    assert(!spot.incident({2.1f,0,0}, ray)); // outside a 45 degree cone
    assert(spot.incident({1,0,0}, ray) < spot.incident({0,0,0}, ray));
    // The Inspector value 0.5 gives exponent 2. Test halfway into the cone.
    assert(std::abs(SceneLamp::sample(spot.angular, .5f) - .75f) < 1e-5f);
    assert(displayChannel(127.f, true) == 127.f);
    assert(displayChannel(127.f, false) > 127.f);
    const Vec up{0,0,1}, down{0,0,-1};
    assert(highlightGGX(finishes[0], up, up, down) == 0);
    assert(highlightGGX(finishes[0], up, down, up) == 0);
    float peak = highlightGGX(finishes[0], up, up, up);
    assert(peak > highlightGGX(finishes[0], up, up, {.8f,0,.6f}));
    assert(peak > highlightGGX({.04f, .6f}, up, up, up));
    const auto& omni = sceneLights[1];
    assert(!omni.incident({0,0,3}, ray));
    assert(omni.incident({0,0,2.5f}, ray) > 0);
    assert(sceneLights[2].incident({0,0,200}, ray) == 1);
    assert(ray.y > 0.99f);
    static State s{};
    resetLights(s);
    Vec lit = sceneIrradiance(s, {0,0,0}, {0,0,1});
    assert(lit.x > 0 && lit.y == 0 && lit.z == 0);

    static Work w{};
    s.w = 101; s.h = 101; s.zoom = 100;
    s.eye = {0,0,5}; s.fwd = {0,0,-1}; s.right = {1,0,0}; s.up = {0,1,0};
    s.object[0].worldScale = 1;
    s.joint[0][0] = euler(0,0,0,{0,0,0});
    s.visibleMask = 1;
    prepareContacts(s);
    assert(s.contacts == 1);
    assert(s.batch[0].bounds[0].columns);
    auto pixel = [&](int x, float distance) {
        unsigned depth = unsigned(kDepth / distance);
        w.px[0][x] = (depth << 16) | 0xffff;
        shadeContacts(s,w,50,51);
        const auto value = w.px[0][x];
        assert((value >> 16) == depth);
        return uint16_t(value);
    };
    // Caster radius 0.25. Shade only receivers inside its short projection.
    assert(pixel(50,5.4f) != 0xffff);
    assert(pixel(50,5.8f) > pixel(50,5.4f));
    assert(pixel(50,7) == 0xffff);
    assert(pixel(50,4) == 0xffff);
    assert(pixel(50,5.2f) == 0xffff);
    assert(pixel(60,5.4f) == 0xffff);
    s.visibleMask = 0;
    prepareContacts(s);
    assert(!s.contacts && pixel(50,5.4f) == 0xffff);

    // Looking straight down onto an XZ decal. Test both sides of its box,
    // an excluded receiver, background pixels and rotation of the UV axes.
    static uint32_t image[256];
    static uint8_t fade[66];
    for (int i=0; i<256; ++i) image[i] = (i%16 < 8) ? 0xff0000ffu : 0x00ff00ffu;
    for (int i=0; i<=32; ++i) {
        fade[i] = 255 - 255*i/32;
        fade[33+i] = 255 - 255*i*i/1024;
    }
    s.decalCount=1;
    auto& d=s.decals[0];
    d.axis[0]={1,0,0}; d.axis[1]={0,0,1}; d.axis[2]={0,1,0};
    d.pixels=image; d.fade=fade; d.mask=1;
    s.layers[0]=1; s.layers[1]=2;
    prepareDecals(s);
    auto stamp = [&](int x, float distance, int slot=0) {
        unsigned depth = distance ? unsigned(kDepth/distance) : 0;
        w.receiver[0][x] = slot;
        w.px[0][x] = (depth<<16) | 0xffff;
        paintDecals(s,w,50,51);
        assert((w.px[0][x]>>16) == depth);
        return uint16_t(w.px[0][x]);
    };
    assert(stamp(43,5)==0xf800 && stamp(57,5)==0x07e0);
    assert(stamp(43,5,1)==0xffff && stamp(57,0)==0xffff);
    assert(stamp(43,3)==0xffff && stamp(43,7)==0xffff && stamp(76,5)==0xffff);
    assert(stamp(43,5.5f)>stamp(43,4.5f) && stamp(43,4.5f)>0xf800);
    d.axis[0]={-1,0,0}; d.axis[2]={0,-1,0};
    prepareDecals(s);
    assert(stamp(43,5)==0x07e0 && stamp(57,5)==0xf800);
}
