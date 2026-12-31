// SpringArm3D is a physics node, including when its only child is a marker.
// Store node identities, not Bullet slots (which change across scene loads).
struct ArmException {
    int arm, armGeneration, body, bodyGeneration;
    bool live() const {
        return arm && nodes[arm].gen == armGeneration && nodes[arm].def &&
               nodes[body].gen == bodyGeneration && nodes[body].def;
    }
};
static ArmException armExceptions[64];

static V armException(int arm, int method, V rid) {
    int id = rid.i;
    bool clear = method == M_clear_excluded_objects;
    if (!clear && (!arm || id <= 0 || id > high || !nodes[id].def ||
        (rid.t == BODY_RID && rid.x != nodes[id].gen)))
        return boolean(false);
    ArmException *empty = nullptr;
    for (auto &entry : armExceptions) {
        if (!entry.live()) {
            empty = &entry;
        } else if (entry.arm == arm && (clear || entry.body == id)) {
            if (method != M_add_excluded_object) entry = {};
            if (!clear) return method == M_remove_excluded_object ? boolean(true) : V{};
        }
    }
    if (method == M_remove_excluded_object) return boolean(false);
    if (!clear) {
        if (empty) *empty = {arm, nodes[arm].gen, id, nodes[id].gen};
        else fail(112);
    }
    return {};
}

static void armPoint(V point) {
    vector(20, point);
    send((3 << 8) + 192);
}

// Camera origin and the four corners of the near plane, in camera space.
static void cameraHull(int id) {
    auto &v = nodes[id].v;
    float angle = v[P_fov].real() * .00872664626f;
    float nearPlane = v[P_near].real();
    float radius = nearPlane * sinf(angle) / cosf(angle);
    bool horizontal = cameraLens[nodes[id].def] < 0;
    float x = horizontal ? radius : radius * (1024.f / 600);
    float y = horizontal ? radius * (600.f / 1024) : radius;
    send((3 << 8) + 191, 5);
    armPoint(vec3());
    for (int i = 0; i < 4; ++i)
        armPoint(vec3(i & 1 ? x : -x, i & 2 ? y : -y, -nearPlane));
}

// Reconstruct the last clear fraction from one sweep, as in dynamics/queries.js.
static float armSafeFraction(float fraction, float length) {
    if (fraction <= 0 || fraction >= 1) return fraction;
    const bool jolt = (armFlags & 32) != 0;
    int steps = 8;
    if (jolt) {
        steps = 4;
        float mm = __builtin_fabsf(length) * 1000;
        for (float threshold = 32; steps < 16 && mm >= threshold; threshold *= 2) ++steps;
    }
    float low = 0, high = 1, weight = .5f;
    for (int i = 0; i < steps; ++i) {
        float mid = low + (high - low) * weight;
        if (jolt ? mid > fraction : mid >= fraction) {
            high = mid;
            weight = (!jolt && i && low == 0) ? .25f : .5f;
        } else {
            low = mid;
            weight = (!jolt && i && high == 1) ? .75f : .5f;
        }
    }
    return low;
}

static float castArm(int id, int eye, const ArmSpec &spec, V t, V axis, float length) {
    auto &v = nodes[id].v;
    int mask = v[P_collision_mask].num();
    if (!length || !mask) return length;
    V end = vec3(t.x + axis.x * length, t.y + axis.y * length, t.z + axis.z * length);
    for (const auto &e : armExceptions)
        if (e.arm == id && e.live() && bodyFor[e.body] >= 0 && nodes[e.body].inside)
            send((bodyFor[e.body] << 8) + 125);
    if (!spec.kind && !eye) {
        const int32_t points[] = {fixedCoord(t.x), fixedCoord(t.y), fixedCoord(t.z),
                                  fixedCoord(end.x), fixedCoord(end.y), fixedCoord(end.z)};
        if (!error && c3dRayProbe(points, mask, 9, 0))
            return __builtin_fabsf(length) * (world(14, 6) / 65536.f) - v[P_margin].real();
        return length;
    }
    // A convex sweep ignores objects already intersecting the starting
    // pose. The explicit margin is subtracted only in the ray path.
    int kind = spec.kind;
    V rotation = t;
    if (!kind) {
        cameraHull(eye);
        rotation = transformAt(eye, true);
        kind = 5;
    } else if (kind == 5) {
        send((3 << 8) + 191, spec.count);
        for (int j = 0; j < spec.count; ++j) armPoint(spec.points[j]);
    }
    pose(t, end);
    send(38, mask);
    send(39, -1);
    send(40, armFlags);
    send(41, kind);
    vector(10, spec.half);
    vector(13, vec3(rotation.rx, rotation.ry, rotation.rz));
    put(16, 0);
    send(49, 1);
    send(50, 0);
    if (world(126, 3) && world(127, 0))
        return length * armSafeFraction(world(14, 6) / 65536.f, length);
    return length;
}

static void updateArm(int id) {
    if (error || !canProcess(id) || nodes[id].queued) return;
    int eye = 0;
    for (int child = nodes[id].last; child; child = nodes[child].prev) {
        if (def(child).kind == K_Camera3D) { eye = child; break; }
    }
    for (const auto &spec : armSpecs) {
        if (spec.def != nodes[id].def) continue;
        V t = transformAt(id, true);
        V z = rotate(vec3(0,0,1), vec3(t.rx,t.ry,t.rz));
        float length = castArm(id, eye, spec, t, z, nodes[id].v[P_spring_length].real());
        armLengths[id] = length;
        V point = vec3(t.x + z.x*length, t.y + z.y*length, t.z + z.z*length);
        for (int child = nodes[id].first; child; child = nodes[child].next) {
            if (def(child).kind >= K_Node3D && !nodes[child].queued)
                write(node(child), P_global_position, point);
        }
        return;
    }
}
