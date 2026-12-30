// Compare exactly three seconds of fixed steps with physics_reference.gd.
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
    int ball = find(root, "Ball"), player = find(root, "Player"), ray = find(root, "Ray");
    assert(worldActive && ball && player && ray && !error);
#if WITH_LAMPS
    int sun = find(root, "Sun");
    assert(sun && lampSlots[nodes[sun].def] == 1);
    assert(truth(nodes[sun].v[P_visible]) && truth(nodes[sun].v[P_shadow_enabled]));
    assert(nodes[sun].v[P_light_energy].real() == 0.75f);
#endif
    int fps = atoi(argv[1]);
    for (int i = 1; i <= 3 * fps; i++) {
        // Round timestamps up to avoid dropping a tick at exact boundaries.
        stepHost((1000 * i + fps - 1) / fps + 1 - frame.nowMs);
        if (i % (fps / 2))
            continue;
        printf("%d %.6f %.6f %d %d\n", nodes[root].v[FIELD_hits].num(), nodes[ball].v[P_position].y,
               nodes[player].v[P_position].y, truth(builtin(node(player), M_is_on_floor, {})),
               truth(builtin(node(ray), M_is_colliding, {})));
    }
    assert(!error);
    world(0);
}
