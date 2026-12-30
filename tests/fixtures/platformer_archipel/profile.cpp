// Fixed inputs, time and scene on S31. Sampling is outside Bullet and drawing.
#include <stdint.h>
#include <initializer_list>
static uint32_t digest = 1;
template<class Vector> static void hashVector(Vector v) {
    for (float f : {v.x, v.y, v.z}) {
        uint32_t bits;
        __builtin_memcpy(&bits, &f, sizeof(bits));
        digest = (digest ^ bits) * 16777619u;
    }
}
template<class State> static void sampleBody(const State &s) {
    hashVector(s.p);
    hashVector(s.r);
    hashVector(s.v);
    hashVector(s.w);
}
#define C3D_TEST_BODY_SAMPLE sampleBody
#define core_app play
#include "app.cpp"
#undef core_app
#undef C3D_TEST_BODY_SAMPLE

extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    static unsigned index;
    const unsigned k = index++;
    frame->nowMs = 1000 + k * 134;
    frame->deltaMs = k ? 134 : 0;
    bool walk = k >= 25 && k < 32;
    bool jump = k >= 32 && k < 37;
    bool fire = k == 18 || k == 23 || k == 41;
#if WITH_TOUCH_BUTTONS
    // Lift the single APP1 contact before pressing the forward+jump pad.
    walk = walk && k < 31;
    frame->touchX = walk ? 133 : jump ? 952 : fire ? 965 : -1;
    frame->touchY = walk ? 359 : jump ? 504 : fire ? 285 : -1;
#else
    frame->touchX = walk ? 156 : jump ? 850 : fire ? 950 : -1;
    frame->touchY = walk ? 352 : jump ? 444 : fire ? 370 : -1;
#endif
    if (auto result = app::play(frame))
        return result;
#if TRAIL_COUNT
    if (fire) {
        unsigned active = 0, live = 0;
        for (const auto &s : app::trailState) {
            if (!s.live || !app::nodes[s.id].inside || app::nodes[s.id].gen != s.gen) continue;
            ++active;
            live += s.live;
        }
        app::TextBuffer<80> shot{};
        shot.put("SHOT k=");
        shot.digits(k);
        shot.put(" held=");
        shot.digits(app::strength("shoot") > 0);
        shot.put(" emitters=");
        shot.digits(active);
        shot.put(" particles=");
        shot.digits(live);
        frame->log(shot.b);
    }
#endif
    if (!k) {
        app::core_world(nullptr, 252, -1);
        return 0;
    }
    static uint32_t rgb = 1;
    for (int y = 0; y < frame->height; ++y)
        for (int x = 0; x < frame->width; ++x)
            rgb = (rgb ^ frame->pixels[y * frame->stride + x]) * 16777619u;
    if (k % 8 == 0) {
        auto &stats = app::stats;
        if (stats.steps != 128) return 99;
        app::TextBuffer<160> line{};
        auto add = [&](const char *key, unsigned value) {
            line.put(key);
            line.digits(value);
        };
        add("ISLAND k=", k);
        add(" state=", digest & 0x7fffffff);
        add(" rgb=", rgb & 0x7fffffff);
        add(" step=", stats.solver);
        add(" cast=", stats.queries);
        add(" total=", stats.total);
        add(" collision=", app::core_world(nullptr, 252, 2));
        add(" rows=", app::core_world(nullptr, 252, 5));
        add(" ui=", stats.ui);
        add(" push=", stats.push);
        add(" pull=", stats.pull);
        frame->log(line.b);
        app::core_world(nullptr, 252, -1);
        stats = {};
    }
    return k == 64;
}
