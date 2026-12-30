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
    for (int i = 0; i < 360; i++) {
        int dt = (i + 1) * 1000 / 60 - i * 1000 / 60;
        if (i >= 60 && i < 84)
            stepHost(dt, 56, 222);
        else if (i >= 120)
            stepHost(dt, 968, 378);
        else
            stepHost(dt);
        if (i == 59) capture("drive.raw");
        if (i == 90) capture("turn.raw");
        if ((i+1)%30) continue;
        auto &car = nodes[states[wheels[0].slot].id].v;
        V p = car[P_position], velocity = car[P_linear_velocity];
        int grounded = 0;
        for (auto &w : wheels) {
            V obj = node(w.id);
            if (truth(builtin(obj, M_is_in_contact, {}))) {
                ++grounded;
                V floor = builtin(obj, M_get_contact_body, {});
                assert(validNode(floor) && def(idOf(floor)).kind == K_StaticBody3D);
                V point = builtin(obj, M_get_contact_point, {});
                V normal = builtin(obj, M_get_contact_normal, {});
                assert(point.y > -.0001f && point.y < .0001f && normal.y > .999f);
                float skid = builtin(obj, M_get_skidinfo, {}).real();
                assert(skid >= 0 && skid <= 1);
            }
        }
        printf("%d %.5f %.5f %.5f %.5f %.5f %.5f %.5f %.5f %d %.5f\n", i+1,
               p.x,p.y,p.z,velocity.x,velocity.y,velocity.z,car[P_steering].real(),
               car[P_engine_force].real(), grounded,builtin(node(wheels[0].id), M_get_rpm, {}).real());
    }
}
