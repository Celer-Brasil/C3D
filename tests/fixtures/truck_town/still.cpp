// S31 diagnostic only. Hold frame 75 so a scanline screenshot cannot mix
// different poses. Allow actual touches on the HUD without advancing time.
#define core_app replay_step
#include "app.cpp"
#undef core_app
extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    static int k, elapsed;
    static bool down;
    if (k == 81) {
        // End the simulated touch before accepting the first real HUD tap.
        frame->touchX = frame->touchY = -1;
        frame->deltaMs = 0;
    } else if (k > 81) {
        if (!down && frame->touchX < 0) {
            frame->left = frame->top = frame->right = frame->bottom = 0;
            return 0;
        }
        down = frame->touchX >= 0;
        frame->deltaMs = 0;
    } else {
        frame->touchX = k == 2 ? 725 : k == 4 ? 512 : -1;
        frame->touchY = k == 2 ? 464 : k == 4 ? 300 : -1;
        frame->deltaMs = !k ? 0 : k < 6 ? 17 : k % 3 == 0 ? 16 : 17;
        if (k >= 66) {
            frame->touchX = 968;
            frame->touchY = 222;
        }
        elapsed += frame->deltaMs;
    }
    frame->nowMs = elapsed;
    int rc = app::replay_step(frame);
    if (!rc && ++k >= 82 && !down && app::worldActive) {
        using namespace app;
        int town = nodes[root].next;
        int body = find(town, "InstancePos/car/Body");
        int meter = find(town, "%Speedometer");
        int bar = find(town, "%Turbometer");
        int label = find(bar, "Label");
        if (!meter || !body || !bar || !label) return 101;
        Buffer b{};
        b.put("CITY x_mm=");
        b.digits(roundToInt(nodes[body].v[P_position].x * 1000));
        b.put(" charge_milli=");
        b.digits(roundToInt(nodes[bar].v[P_value].real() * 1000));
        b.put(" angle_mrad=");
        b.digits(roundToInt(nodes[label].v[P_rotation].real() * 1000));
        b.put(" ");
        b.put(str(nodes[meter].v[P_text]));
        frame->log(b.b);
    }
    return rc;
}
