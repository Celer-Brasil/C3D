// Exercise the same GDScript assertions on the S31, including multi-step frames.
#define core_app play
#include "app.cpp"
#undef core_app
extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    static unsigned index;
    // One extra millisecond avoids stopping just short of a tick in float.
    frame->nowMs = 1000 + 100 * index + (index != 0);
    frame->deltaMs = index ? 100 + (index == 1) : 0;
    frame->touchX = frame->touchY = -1;
    if (auto result = app::play(frame)) return result;
    auto &fields = app::nodes[app::root].v;
    if (fields[FIELD_tick].num() != fields[FIELD_checks].num()) {
        frame->log("RAYLAB failed");
        return 99;
    }
    if (index++ < 20) return 0;
    if (fields[FIELD_checks].num() != 120) return 98;
    frame->log("RAYLAB checks=120");
    return 1;
}
