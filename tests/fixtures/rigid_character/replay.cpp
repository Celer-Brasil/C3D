#include <cassert>
#ifdef CELER_APP_JOBS_V1
#include <thread>
struct Worker {
    std::thread thread;
    int requests = 0, joined = 0;
    static int fork(void *ctx, void (*fn)(void *), void *arg) {
        auto &w = *static_cast<Worker *>(ctx);
        assert(!w.thread.joinable());
        // Exercise both the parallel path and occasional fallback on each pass.
        if (++w.requests % 5 == 0)
            return 0;
        w.thread = std::thread(fn, arg);
        return 1;
    }
    static void join(void *ctx) {
        auto &w = *static_cast<Worker *>(ctx);
        w.thread.join();
        ++w.joined;
    }
};
#endif
using namespace app;
extern bool forceFullRaster;

// Run after the short replay so these mutations cannot affect the reference.
static void checkGround(int id, int cast) {
    int floor = find(root, "GridMap"), lift = find(root, "Elevator1");
    assert(floor && lift && castSlots.has(cast) && tickSlots[1].has(id));
    auto check = [&](bool expected) {
        raycast(cast);
        assert(!error && hits[cast] == expected);
    };
    auto move = [](int nodeId, V p) {
        nodes[nodeId].v[P_position] = p;
        syncBody(bodyFor[nodeId]);
    };
    auto &probe = nodes[cast];
    auto &p = nodes[id].v[P_position];
    check(true);
    check(true);
    probe.v[P_enabled] = boolean(false);
    check(false);
    probe.v[P_enabled] = boolean(true);
    check(true);
    probe.v[P_position].y += 30;
    check(false);
    probe.v[P_position].y -= 30;
    check(true);
    p.y += 30;
    check(false);
    p.y -= 30;
    check(true);
    // Keep the probe stationary. Neither a previous miss nor a hit on the
    // moving lift may survive into the next query.
    V original = nodes[floor].v[P_position];
    move(floor, vec3(0, -50, 0));
    check(false);
    move(lift, vec3(p.x, p.y - 1, p.z));
    check(true);
    move(lift, vec3(0, 50, 0));
    check(false);
    move(floor, original);
    check(true);
}

int main(int argc, char **argv) {
    forceFullRaster = argc >= 3 && !strcmp(argv[2], "full");
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
#ifdef CELER_APP_JOBS_V1
    Worker worker;
    if (argc >= 3 && !strcmp(argv[2], "jobs")) {
        frame.bytes = sizeof(extended);
        extended.ctx = &worker;
        extended.forkFrame = Worker::fork;
        extended.joinFrame = Worker::join;
    }
#else
    if (argc >= 3 && !strcmp(argv[2], "jobs"))
        printf("JOBS unavailable (legacy APP1 SDK)\n");
#endif
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int id = find(root, "Cubio"), cast = find(id, "ShapeCast3D");
    assert(TICKS == 120 && MAX_STEPS >= 12 && worldActive && id && cast && !FRAME_RAYS);
    int stride = argc >= 2 ? atoi(argv[1]) : 12;
    int seen[BODY_COUNT]{}, total = 0, peak = 0, removed = 0;
    bool falling = false, landed = false;
    int partial = 0, unchanged = 0;
    for (int tick = 0; tick <= (stride == 1 ? 540 : 9600); tick += stride) {
        if (stride == 12) {
            assert(frame.left >= 0 && frame.top >= 0 && frame.right <= 1024 && frame.bottom <= 600);
            int area = (frame.right - frame.left) * (frame.bottom - frame.top);
            assert(area >= 0 && (!forceFullRaster || area == 1024 * 600));
            unchanged += area == 0;
            partial += area > 0 && area < 1024 * 600;
            // Model the panel. Only the advertised rectangle is presented.
            static uint16_t panel[1024 * 600];
            assert(frame.left <= frame.right && frame.top <= frame.bottom);
            for (int y = frame.top; y < frame.bottom; ++y) {
                int offset = y * 1024 + frame.left;
                memcpy(panel + offset, pixels + offset, (frame.right - frame.left) * sizeof(uint16_t));
            }
            assert(memcmp(panel, pixels, sizeof(panel)) == 0);
            unsigned checksum = 0;
            for (auto pixel : panel)
                checksum = 31u * checksum + pixel;
            printf("FRAME %d %08x\n", tick, checksum);
        }
        int live = 0;
        unsigned used = 0;
        for (int j = 0; j < BODY_COUNT; j++) {
            int k = states[j].id;
            if (!spatialMeta[bodies[j].def].pooled)
                continue;
            if (!k) {
                if (seen[j])
                    ++removed;
                seen[j] = 0;
                continue;
            }
            assert(nodes[k].inside && nodes[k].parent == root && bodyFor[k] == j);
            assert(bodies[j].meshes && !(used & bodies[j].meshes));
            used |= bodies[j].meshes;
            V p = nodes[k].v[P_position];
            if (seen[j] != nodes[k].gen) {
                ++total;
                assert(p.y == 15 && p.x >= -5 && p.x <= 5 && p.z >= -5 && p.z <= 5);
                seen[j] = nodes[k].gen;
            }
            ++live;
            if (p.y < 12 && states[j].v.y < -1)
                falling = true;
            if (p.y > 1.45 && p.y < 1.55 && __builtin_fabsf(states[j].v.y) < .1f)
                landed = true;
        }
        peak = hi(peak, live);
        V p = nodes[id].v[P_position], v = nodes[id].v[P_linear_velocity];
        assert(equal(nodes[id].v[P_rotation], vec3()));
        if (tick == 60 || tick == 120 || tick == 132 || tick == 144 || tick == 156 || tick == 180 ||
            tick == 204 || tick == 240 || tick == 264 || tick == 300 || tick == 360 || tick == 420 ||
            tick == 540)
            printf("RIGID [%d,%f,%f,%f,%f,%d,%d]\n", tick, p.x, p.y, p.z, v.y, hits[cast], total);
        int ms = (tick + stride) * 1000 / TICKS + (stride == 1) - frame.nowMs;
        if (tick >= 120 && tick < 132)
            stepHost(ms, 850, 444);
        else if (tick >= 360 && tick < 372)
            stepHost(ms, 960, 64);
        else
            stepHost(ms);
    }
#ifdef CELER_APP_JOBS_V1
    if (extended.ctx) {
        if (argc >= 4 && atoi(argv[3]) == 2) {
            // No expansion pass. Static frames can skip one or both jobs.
            assert(worker.requests > 0 && worker.requests <= 2 * 802);
        } else {
            // Two passes per frame plus expansion only for large dirty regions.
            assert(worker.requests > 2 * 802 && worker.requests <= 3 * 802 - unchanged);
        }
        assert(worker.joined == worker.requests - worker.requests / 5);
        assert(!worker.thread.joinable());
        printf("JOBS requests=%d joined=%d\n", worker.requests, worker.joined);
    }
#endif
    if (stride == 12 && !forceFullRaster) {
        assert(partial && unchanged);
        printf("DAMAGE partial=%d unchanged=%d\n", partial, unchanged);
    }
    printf("POOL total=%d peak=%d removed=%d falling=%d landed=%d\n", total, peak, removed, falling, landed);
    if (stride == 12)
        assert(total >= 39 && total <= 40 && peak == 16 && removed > 0 && falling && landed);
    if (stride == 1)
        checkGround(id, cast);
    assert(!error);
    world(0);
}
