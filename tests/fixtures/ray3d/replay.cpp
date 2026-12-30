#include <cassert>
using namespace app;
int main() {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    assert(camera && worldActive && TICKS == 60);
    for (int i = 1; i <= 20; ++i) {
        stepHost(i * 1000 / 60 + 1 - frame.nowMs);
        auto *v = nodes[root].v;
        V p = nodes[camera].v[P_position];
        printf("RAY [%d,%d,%.7f,%.7f,%.7f]\n", v[FIELD_tick].num(), v[FIELD_checks].num(), p.x, p.y, p.z);
        assert(!error);
    }
    // Stress the lifetime of a saved hit, the parameters and their exclude
    // array across collection, both within a frame and between frames.
    for (int i = 0; i < 100; ++i)
        stepHost(200);
    assert(!error && nodes[root].v[FIELD_tick].i == nodes[root].v[FIELD_checks].i);
    world(0);
}
