// VehicleWheel3D nodes are children of their chassis, not separate bodies.
// Bullet uses a zero-based wheel number local to each chassis.
struct WheelState {
    int id, generation, slot, index;
    bool initialized;
    float config[9], drive[3];
    bool live() const {
        return id && nodes[id].gen == generation && nodes[id].inside &&
               states[slot].id && nodes[id].parent == states[slot].id;
    }
    float read(int op) const {
        return float(world((slot << 8) + op, index)) / 65536.f;
    }
};
constexpr int WHEEL_COUNT = sizeof(wheelDefs) / sizeof(*wheelDefs);
WheelState wheels[WHEEL_COUNT];

void openVehicles() {
    for (int i = 0; i < WHEEL_COUNT; ++i) {
        auto &w = wheels[i];
        int id = byDef[wheelDefs[i].def];
#if WITH_COMPOSITION
        if (id && w.id == id && w.generation == nodes[id].gen &&
            states[w.slot].id == nodes[id].parent && w.live())
            continue;
#endif
        w = {};
        if (!id)
            continue;
        int parent = nodes[id].parent;
        if (!parent || def(parent).kind != K_VehicleBody3D || bodyFor[parent] < 0) {
            fail(94);
            return;
        }
        // Until the first solve the authored mount is the local wheel pose.
        nodes[id].v[P_position] = wheelDefs[i].mount;
        nodes[id].v[P_rotation] = wheelDefs[i].rotation;
        w.id = id;
        w.generation = nodes[id].gen;
        w.slot = bodyFor[parent];
        for (int j = 0; j < i; ++j)
            if (wheels[j].id && wheels[j].slot == w.slot)
                ++w.index;
    }
}

void driveVehicles() {
    constexpr int keys[] = {P_wheel_radius, P_wheel_rest_length, P_suspension_stiffness,
                            P_suspension_travel, P_suspension_max_force, P_damping_compression,
                            P_damping_relaxation, P_wheel_friction_slip, P_wheel_roll_influence};
    for (int i = 0; i < WHEEL_COUNT; ++i) {
        auto &w = wheels[i];
        if (!w.live())
            continue;
        const auto &v = nodes[w.id].v;
        const auto &car = nodes[states[w.slot].id].v;
        int base = w.slot << 8;
        bool changed = !w.initialized;
        for (int j = 0; j < 9; ++j) {
            float value = v[keys[j]].real();
            changed |= value != w.config[j];
            w.config[j] = value;
        }
        if (changed) {
            const auto &spec = wheelDefs[i];
            vector(0, spec.mount);
            vector(3, spec.direction);
            vector(6, spec.axle);
            for (int j = 0; j < 9; ++j)
                put(9 + j, w.config[j]);
            send(base + 150, w.index);
        }
        // Reapplying an unchanged command would wake a resting chassis.
        float force = (truth(v[P_use_as_traction]) ? car : v)[P_engine_force].real();
        float brake = car[P_brake].real();
        float steering = (truth(v[P_use_as_steering]) ? car : v)[P_steering].real();
        if (!brake)
            brake = v[P_brake].real();
        if (!w.initialized || force != w.drive[0] || brake != w.drive[1] || steering != w.drive[2]) {
            put(0, w.drive[0] = force);
            put(1, w.drive[1] = brake);
            put(2, w.drive[2] = steering);
            send(base + 151, w.index);
        }
        w.initialized = true;
    }
}

void sampleWheels() {
    for (int i = 0; i < WHEEL_COUNT; ++i) {
        const auto &w = wheels[i];
        if (!w.live() || !w.initialized)
            continue;
        const auto &spec = wheelDefs[i];
        auto &v = nodes[w.id].v;
        V mount = spec.mount, axis = spec.direction;
        float length = w.read(155);
        v[P_position] = vec3(mount.x + axis.x * length, mount.y + axis.y * length, mount.z + axis.z * length);
        V r = composeBasis(basisOf(spec.rotation), V{BASIS, 0, -w.read(156), w.drive[2], 0});
        v[P_rotation] = vec3(r.x, r.y, r.z);
    }
}

V wheelCall(int id, int method) {
    for (const auto &w : wheels) {
        if (w.id != id || !w.live())
            continue;
        if (method == M_get_rpm)
            return number(w.read(153) * (60.f * TICKS / 6.283185307f));
        if (method == M_get_skidinfo)
            return number(w.read(154));
        if (method == M_get_contact_point || method == M_get_contact_normal) {
            int op = method == M_get_contact_point ? 157 : 160;
            return vec3(w.read(op), w.read(op + 1), w.read(op + 2));
        }
        int hit = world((w.slot << 8) + 152, w.index) - 1;
        int body = hit >= 0 && hit < BODY_COUNT ? states[hit].id : 0;
        return method == M_is_in_contact ? boolean(body != 0) : node(body);
    }
    fail(94);
    return {};
}

#if APP_PROFILE
void reportVehicle() {
    if (!screen->log)
        return;
    for (const auto &w : wheels) {
        if (!w.live() || !w.initialized || w.index)
            continue;
        const auto &v = nodes[states[w.slot].id].v;
        int contacts = 0;
        for (const auto &other : wheels)
            if (other.live() && other.slot == w.slot && world((w.slot << 8) + 152, other.index))
                ++contacts;
        TextBuffer<144> line{};
        line.put("APP1 vehicle=");
        line.digits(w.slot);
        line.put(" ground=");
        line.digits(contacts);
        line.put(" rpm=");
        line.digits(roundToInt(wheelCall(w.id, M_get_rpm).real()));
        line.put(" steer_mrad=");
        line.digits(roundToInt(1000 * v[P_steering].real()));
        line.put(" force=");
        line.digits(roundToInt(v[P_engine_force].real()));
        screen->log(line.b);
    }
}
#endif
