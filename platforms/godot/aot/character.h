// Kinematic character, fixed-step motion. Sweep queries use the same
// signed Q16.16 format and safe margin as the Bullet bridge.
V slidePlane(V v, V normal) {
    float into = dot3(v, normal);
    return into < 0 ? binary(Sub, v, binary(Mul, normal, number(into))) : v;
}
int sweepCharacter(int i, V motion, V &normal, V &remaining, bool snap = false, int ignore = 0) {
    float distance2 = dot3(motion, motion);
    if (distance2 <= 1.e-12f)
        return false;
    auto &v = nodes[states[i].id].v;
    vector(0, motion);
    int hit = world((i << 8) + 15, ignore);
    if (!hit && snap)
        return false;
    auto component = [](int k) { return float(world(14, k)) * (1.f / 65536); };
    if (hit) {
        normal = vec3(component(3), component(4), component(5));
        float f = component(6) - v[P_safe_margin].real() / sqrtf(distance2);
        remaining = binary(Mul, motion, number(1 - (f > 0 ? f : 0)));
        motion = binary(Sub, motion, remaining);
        if (snap && dot3(normal, v[P_up_direction]) < cosf(v[P_floor_max_angle].real()))
            return false;
    }
    v[P_position] = binary(Add, v[P_position], motion);
    syncBody(i);
    return hit;
}
// The sweep result uses one-based body IDs. Remember the platform pose
// across fixed steps and exclude it from the carry sweep.
void land(int i, int hit, V normal) {
    auto &s = slides[i];
    s.floor = normal;
    if (hit <= 0 || hit > BODY_COUNT) {
        fail(83);
        return;
    }
    int id = states[hit - 1].id;
    if (def(id).layer & nodes[states[i].id].v[P_platform_floor_layers].num()) {
        s.platform = hit;
        s.anchor = nodes[id].v[P_position];
    }
}
bool moveCharacter(int i) {
    syncBody(i);
    auto &v = nodes[states[i].id].v;
    auto &s = slides[i];
    bool grounded = truth(s.floor);
    int platform = s.platform;
    V carry = vec3();
    if (platform) {
        V p = nodes[states[platform - 1].id].v[P_position], normal, remaining;
        carry = binary(Sub, p, s.anchor);
        sweepCharacter(i, carry, normal, remaining, false, platform);
    }
    s = {};
    s.platformVelocity = vec3();
    V up = v[P_up_direction], &velocity = v[P_velocity];
    V motion = binary(Mul, velocity, number(1.f / TICKS));
    float threshold = cosf(v[P_floor_max_angle].real());
    bool floating = truth(v[P_motion_mode]);
    for (int j = 0; j < v[P_max_slides].num() && !error; j++) {
        V normal, remaining;
        int hit = sweepCharacter(i, motion, normal, remaining);
        if (!hit)
            break;
        ++s.count;
        float vertical = dot3(up, normal);
        if (!floating && vertical >= threshold) {
            land(i, hit, normal);
            float down = dot3(velocity, up);
            if (truth(v[P_floor_stop_on_slope]) && down < 0) {
                V tangent = binary(Sub, velocity, binary(Mul, up, number(down)));
                if (dot3(tangent, tangent) < 1.e-10f) {
                    velocity = vec3();
                    break;
                }
            }
        } else if (!floating && vertical <= -threshold)
            s.ceiling = normal;
        else
            s.wall = normal;
        velocity = slidePlane(velocity, normal);
        motion = slidePlane(remaining, normal);
    }
    float snap = v[P_floor_snap_length].real();
    if (grounded && !floating && !truth(s.floor) && dot3(velocity, up) <= 0 && snap > 0) {
        if (snap < v[P_safe_margin].real())
            snap = v[P_safe_margin].real();
        V normal, remaining;
        int hit = sweepCharacter(i, binary(Mul, up, number(-snap)), normal, remaining, true);
        if (hit)
            land(i, hit, normal);
    }
    V speed = binary(Mul, carry, number(TICKS));
    if (s.platform == platform)
        s.platformVelocity = speed;
    if (platform && !truth(s.floor) && v[P_platform_on_leave].num() != 2) {
        if (v[P_platform_on_leave].num() == 1)
            speed = slidePlane(speed, up);
        velocity = binary(Add, velocity, speed);
    }
    return s.count != 0;
}
