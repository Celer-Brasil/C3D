// Standalone APP1 benchmark. Feed deterministic input through the regular
// game entry and include all physics substeps in the state checksum.
#include <initializer_list>
#include <stdint.h>

static uint32_t digest = 1;
template<class Vector> static void hashVector(Vector v) {
    for (float f : {v.x, v.y, v.z}) {
        uint32_t bits;
        __builtin_memcpy(&bits, &f, sizeof(bits));
        digest = (digest ^ bits) * 16777619u;
    }
}
template<class State> static void hashBody(const State &s) {
    hashVector(s.p);
    hashVector(s.r);
    hashVector(s.v);
    hashVector(s.w);
}
#define C3D_TEST_BODY_SAMPLE hashBody
#define core_app play
#include "app.cpp"
#undef core_app
#undef C3D_TEST_BODY_SAMPLE

extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    static unsigned index;
    const unsigned k = index++;
    frame->nowMs = 1000 + k * 134;
    frame->deltaMs = k ? 134 : 0;
    const bool launch = k >= 10 && k < 19;
    frame->touchX = k == 1 ? 210 : launch ? 970 : -1;
    frame->touchY = k == 1 ? 226 : launch ? 450 : -1;
    uint32_t rc = app::play(frame);
    if (rc)
        return rc;
    // Inspect the entire RGB565 frame, including pixels outside the reported
    // dirty rectangle. Keep the readback outside the renderer's timing.
    static uint32_t rgb = 1, updated;
    for (int y = 0; y < frame->height; ++y) {
        const uint16_t *src = frame->pixels + y * frame->stride;
        for (int x = 0; x < frame->width; ++x)
            rgb = (rgb ^ src[x]) * 16777619u;
    }
    updated += (frame->right - frame->left) * (frame->bottom - frame->top);
    if (k && k % 9 == 0) {
        auto &stats = app::stats;
        app::TextBuffer<144> line{};
        line.put("REPLAY k=");
        line.digits(k);
        line.put(" hash=");
        line.digits(digest & 0x7fffffff);
        line.put(" solver=");
        line.digits(stats.solver);
        line.put(" steps=");
        line.digits(stats.steps);
        line.put(" draw=");
        line.digits(stats.raster);
        line.put(" rgb=");
        line.digits(rgb & 0x7fffffff);
        line.put(" pixels=");
        line.digits(updated);
        line.put(" ui=");
        line.digits(stats.ui);
        line.put(" total=");
        line.digits(stats.total);
        updated = 0;
        frame->log(line.b);
        // Contact iterations are part of constraints. Keep this independent
        // of the main replay row so old captures remain comparable.
        app::TextBuffer<144> detail{};
        detail.put("BULLET k=");
        detail.digits(k);
        auto metric = [&](const char *name, int i) {
            detail.put(name);
            detail.digits(app::core_world(nullptr, 252, i));
        };
        metric(" collision=", 2);
        metric(" constraints=", 3);
        metric(" iterations=", 4);
        metric(" rows=", 5);
        metric(" fast=", 6);
        frame->log(detail.b);
        app::TextBuffer<112> drawing{};
        drawing.put("RASTER k=");
        drawing.digits(k);
        drawing.put(" pose_kcy=");
        drawing.digits(stats.kcycles[0]);
        drawing.put(" geo_kcy=");
        drawing.digits(stats.kcycles[1]);
        drawing.put(" paint_kcy=");
        drawing.digits(stats.kcycles[2]);
        frame->log(drawing.b);
        app::core_world(nullptr, 252, -1);
        if (stats.steps != (k == 9 ? 56 : 72))
            return 99;
        stats = {};
    }
    return k == 73;
}
