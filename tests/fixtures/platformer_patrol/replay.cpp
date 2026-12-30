#include <cassert>
#include <initializer_list>
extern "C" bool rigVisible(int);
using namespace app;
int main(int argc, char **) {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int id = find(root, "Enemies/Enemy1"), anim = find(id, "Enemy/AnimationPlayer");
    int pivot = find(id, "Enemy/Skeleton"), model = find(id, "Enemy");
    int ray = find(pivot, "RayFloor"), wall = find(pivot, "RayWall");
    int gen = nodes[id].gen;
    assert(id && pivot && anim && ray && wall);
    bool attack = argc > 1;
    // Patrol has a screen-space HUD below Player. Sentinel has only 3D
    // labels, particles and direct touch pads, so no Control traversal.
    assert(bool(WORLD_ONLY) == attack);
    auto measureCenter = [&]() {
        assert(bodyFor[id] >= 0);
        V c = read3((bodyFor[id] << 8) + 135);
        printf("CENTER [%.8f,%.8f,%.8f]\n", c.x, c.y, c.z);
    };
    for (int tick = 0; tick <= 500; tick += 5) {
        if (tick == 5) measureCenter();
        if (!nodes[id].def || gen != nodes[id].gen) {
            assert(attack);
            assert(bodyFor[id] == -1);
            for (const auto &body : states) assert(body.id != id);
            // Keep simulating after queue_free so stale body handles fail here.
            for (int i = 0; i < 25; ++i) stepHost(42);
            printf("FREED %d\n", tick);
            break;
        }
        auto *v = nodes[id].v;
        auto &p = v[P_position], &speed = v[P_linear_velocity];
        auto &a = nodes[anim];
        printf("TRACE [%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,\"%s\",%d,%d,%d]\n",
               tick, p.x, p.y, p.z, speed.x, speed.y, speed.z, nodes[pivot].v[P_rotation].y,
               str(a.animation), truth(v[P_axis_lock_angular_x]), v[P_collision_layer].num(),
               truth(nodes[model].v[P_visible]));
        if (!attack) {
            printf("PATROL [%d", tick);
            for (const char *path : {"Enemies/Enemy1", "Enemies/Enemy2", "Enemies/Enemy3", "Enemies/Enemy4"}) {
                int body = find(root,path);
                assert(body && nodes[body].inside);
                auto &q = nodes[body].v[P_position];
                printf(",%.6f,%.6f,%.6f", q.x,q.y,q.z);
            }
            puts("]");
        }
        assert(rigVisible(0));
        for (int i = 2; i <= 4; ++i) assert(!rigVisible(i));
        if (tick==20) {
            if (attack) assert(rigVisible(1));
            capture("start.raw");
        }
        if (tick==60) capture("hit.raw");
        if (tick==165) {
            if (attack) assert(!rigVisible(1));
            capture("blast.raw");
#if WITH_LABEL3
            int count = find(find(root,"Player"),"%CoinCount");
            assert(count && same(str(nodes[count].v[P_text]),"1"));
            for (int i = nodes[count].first; i; i = nodes[i].next)
                assert(same(str(nodes[i].v[P_text]),"1"));
            assert(textTop < textBottom);
            assert(burstState[0].gen && burstState[0].age > 0);
#endif
        }
        int ms = (tick+5)*1000/TICKS+1-frame.nowMs;
        if (attack && tick>=20 && tick<50) stepHost(ms,156,352);
        else if (attack && tick==50) stepHost(ms,950,370);
        else stepHost(ms);
    }
    if (!attack) {
        int shape = find(id, "Sphere1");
        assert(shape);
        for (bool disabled : {true, false}) {
            write(node(shape), P_disabled, boolean(disabled));
            stepHost(17);
            measureCenter();
        }
    }
    assert(!error);
    world(0);
}
