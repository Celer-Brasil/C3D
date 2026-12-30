#include <cassert>
using namespace app;
int main(int argc, char **) {
    bool wall = argc > 1;
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int id = find(root, "Cubio"), grid = find(root, "GridMap");
    assert(camera && worldActive && TICKS == 120 && MAX_STEPS >= 10 && id && grid);
    float x, y, z;
    while (scanf("%f %f %f", &x, &y, &z) == 3) {
        V q = rayParameters(vec3(x, y + 1.75f, z), vec3(x, y - 1.75f, z));
        append(at(q, 3), bodyRid(id));
        V hit = intersectRay({DIRECT_SPACE, 1}, q);
        // Drive a boolean sensor across cells and empty space. Repeating a
        // segment exercises the hint, then alter filters without moving it.
        const int32_t segment[] = {fixedCoord(x), fixedCoord(y + 1.75f), fixedCoord(z),
                                   fixedCoord(x), fixedCoord(y - 1.75f), fixedCoord(z)};
        auto probe = [&](int mask, bool excludeGrid = false) {
            send((bodyFor[id] << 8) + 125);
            if (excludeGrid) send((bodyFor[grid] << 8) + 125);
            return c3dRayProbe(segment, mask, 9, 1);
        };
        int expected = length(hit) ? bodyFor[grid] + 1 : 0;
        assert(probe(-1) == expected);
        assert(probe(-1) == expected);
        assert(probe(0) == 0);
        assert(probe(-1) == expected);
        assert(probe(-1, true) == 0);
        assert(probe(-1) == expected);
        if (length(hit)) {
            assert(idOf(builtin(hit, M_get, {text("collider")})) == grid);
            printf("HIT %.7f\n", builtin(hit, M_get, {text("position")}).y);
        } else {
            puts("HIT null");
        }
        assert(!error);
        collect();
    }
    for (int tick = 0; tick <= (wall ? 1450 : 800); tick += 10) {
        V p = nodes[id].v[P_position];
        if (tick % 50 == 0)
            printf("POSITION [%d,%.7f,%.7f,%.7f,%d]\n", tick, p.x, p.y, p.z, truth(slides[bodyFor[id]].floor));
        if (tick == 150) capture("start.raw");
        if (tick == 220) capture("jump.raw");
        if (tick == 550) capture("land.raw");
        int ms = (tick + 10) * 1000 / TICKS + 1 - frame.nowMs;
        if (tick >= 150 && tick < (wall ? 1240 : 420))
            stepHost(ms, 850, 444);
        else if (!wall && tick == 660)
            stepHost(ms, 960, 64);
        else
            stepHost(ms);
    }
    assert(!error);
    world(0);
}
