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
    assert(worldActive && !error);
    auto get = [](const char *path) {
        int id = find(root, path);
        assert(id && !error);
        return id;
    };
    for (int i = 0; i < 11; ++i) {
        invoke(node(root), METHOD_change, {integer(i)});
        for (int k = 0; k < 5; ++k) stepHost(17);
        auto p = read(node(get("Rig/Boom/Camera")), P_global_position);
        printf("ARM %d [%f,%f,%f,%f", i, invoke(node(root), METHOD_hit, {}).real(), p.x, p.z,
               nodes[get("Rig/Boom/Follow")].v[P_position].z);
        for (const char *path : {"Ball", "Box", "Ray"}) {
            int id = get(path);
            printf(",%f,%f", builtin(node(id), M_get_hit_length, {}).real(),
                   nodes[nodes[id].first].v[P_position].z);
        }
        puts("]");
        assert(!error && !quit);
    }
}
