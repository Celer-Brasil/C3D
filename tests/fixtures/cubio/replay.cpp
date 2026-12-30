// Controlled setup at ticks 440, 840 and 1360 matches reference.gd.
#include <cassert>
using namespace app;
int main(int argc, char **argv) {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int id = find(root, "Cubio"), lift = find(root, "Elevator1"), bridge = find(root, "Elevator2");
    assert(TICKS == 120 && MAX_STEPS >= 8 && worldActive && id && lift && bridge && camera);
    bool hud = argc == 2 && same(argv[1], "--hud");
    int gauge = hud ? find(id, "Altitude/Gauge") : 0;
    int meters = hud ? find(id, "Altitude/Meters") : 0;
    V *v = nodes[id].v;
    for (int i = 0; i <= 1440; i += 8) {
        if (i == 120 || i == 168 || i == 192 || i == 280 || i == 480 || i == 800 || i == 960 || i == 1144 ||
            i == 1400) {
            V p = v[P_position], eye = nodes[camera].v[P_position];
            if (hud) {
                int height = lo(14, hi(0, int(p.y + .5f)));
                char expected[24];
                snprintf(expected, sizeof expected, "%d / 14 m", height);
                assert(same(str(nodes[meters].v[P_text]), expected));
                assert(nodes[gauge].v[P_value].num() == height);
                assert(ox < 2 && oy < 16);
            }
            printf("CUBIO [%d,%f,%f,%f,%f,%f,%f,%f,%f,%d,%d]\n", i, p.x, p.y, p.z, eye.x, eye.y, eye.z,
                   nodes[lift].v[P_position].y, nodes[bridge].v[P_position].x,
                   truth(slides[bodyFor[id]].floor), truth(nodes[find(id, "WinText")].v[P_visible]));
        }
        if (i == 440 || i == 840 || i == 1360) {
            v[P_velocity] = vec3();
            V p = nodes[i == 440 ? lift : bridge].v[P_position];
            p.y += .96f;
            v[P_position] = i == 1360 ? vec3(0, 14.25, 3) : p;
        }
        // At 15 FPS feed 8 ticks per frame, including when the device can catch up
        // beyond eight. Keep a fraction of a millisecond to avoid float underflow.
        int ms = MAX_STEPS == 8 ? 67 : (i + 8) * 1000 / TICKS + 1 - frame.nowMs;
        if (i >= 120 && i < 192)
            stepHost(ms, 850, 444);
        else if (i == 336)
            stepHost(ms, 960, 64);
        else
            stepHost(ms);
    }
    assert(!error);
    world(0);
}
