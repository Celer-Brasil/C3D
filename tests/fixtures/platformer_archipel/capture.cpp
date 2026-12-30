// Separate visual probe. Drive only the exported touch UI and retain the last
// rendered frame for screencap. No sleep or busy wait inside the APP1 tick.
#define core_app play
#include "app.cpp"
#undef core_app

static_assert(WITH_TOUCH_BUTTONS && TRAIL_COUNT == 3);

extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    static unsigned index, elapsed, since;
    if (index > 31) {
        frame->left = frame->top = frame->right = frame->bottom = 0;
        return frame->nowMs - since >= 25000;
    }
    unsigned k = index++, now = frame->nowMs;
    frame->deltaMs = !k || k == 21 ? 0 : k == 15 || k == 23 ? 34 : 84;
    elapsed += frame->deltaMs;
    frame->nowMs = 1000 + elapsed;
    bool walk = k >= 15 && k <= 20;
    bool fire = k >= 24 && !(k % 2);
    frame->touchX = walk ? 133 : k == 22 ? 850 : fire ? 965 : -1;
    frame->touchY = walk ? (k == 15 ? 414 : 333) : k == 22 || fire ? 285 : -1;
    uint32_t result = app::play(frame);
    frame->nowMs = now;
    if (result || k != 31) return result;

    int emitters = 0, particles = 0;
    for (const auto &s : app::trailState) {
        if (!s.live || !app::nodes[s.id].inside || app::nodes[s.id].gen != s.gen) continue;
        ++emitters;
        particles += s.live;
    }
    app::TextBuffer<96> line{};
    line.put("ISLAND capture emitters=");
    line.digits(emitters);
    line.put(" particles=");
    line.digits(particles);
    line.put(" hold_ms=25000");
    frame->log(line.b);
    since = now;
    return emitters == 3 && particles > 0 ? 0 : 99;
}
