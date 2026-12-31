// Orthogonal Basis values use Godot's Y-X-Z Euler order. Keep snapshots on
// Transform3D values so a script can edit a copy before assigning it back.
extern "C" float sinf(float), cosf(float), atan2f(float, float), asinf(float), sqrtf(float);
V rotate(V, V);
V mix3(V a, V b, float t) {
    return vec3(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t);
}
#if WITH_BASIS
V basisOf(V r) {
    return {BASIS, 0, r.x, r.y, r.z};
}
// The integer payload is otherwise unused on snapshot Basis/Transform3D.
// Zero denotes unit scale. Preserve float precision without growing every V.
float basisScale(V b) {
    float s = 1;
    if (b.i) __builtin_memcpy(&s, &b.i, sizeof(s));
    return s;
}
V withScale(V b, float scale) {
    b.i = 0;
    if (scale != 1) __builtin_memcpy(&b.i, &scale, sizeof(scale));
    return b;
}
V makeTransform(V basis = basisOf(vec3()), V p = vec3()) {
    return {TRANSFORM, basis.i, p.x, p.y, p.z, basis.x, basis.y, basis.z};
}
V scaledPoint(V p, float scale) {
    return vec3(p.x * scale, p.y * scale, p.z * scale);
}
V axisOf(V r, int k) {
    if (k < 0 || k >= 3) {
        fail(80);
        return {};
    }
    return scaledPoint(rotate(vec3(k == 0, k == 1, k == 2), r), basisScale(r));
}
V fromColumns(V x, V y, V z) {
    float pitch = asinf(z.y > 1 ? -1 : z.y < -1 ? 1 : -z.y);
    if (__builtin_fabsf(z.y) > .999999f)
        return basisOf(vec3(pitch, atan2f(-x.z, x.x), 0));
    return basisOf(vec3(pitch, atan2f(z.x, z.z), atan2f(x.y, y.y)));
}
V axisBasis(V a, float angle) {
    if (!angle)
        return basisOf(vec3());
    float len = sqrtf(a.x * a.x + a.y * a.y + a.z * a.z);
    if (len < 1e-7f) {
        fail(81);
        return {};
    }
    float x = a.x / len, y = a.y / len, z = a.z / len, c = cosf(angle), s = sinf(angle), k = 1 - c;
    return fromColumns(vec3(c + k * x * x, k * x * y + s * z, k * x * z - s * y),
                       vec3(k * x * y - s * z, c + k * y * y, k * y * z + s * x),
                       vec3(k * x * z + s * y, k * y * z - s * x, c + k * z * z));
}
V composeBasis(V a, V b) {
    if (b.t == VEC3)
        return scaledPoint(rotate(b, a), basisScale(a));
    if (b.t != BASIS) {
        fail(82);
        return {};
    }
    float scale = basisScale(a) * basisScale(b);
    b.i = 0;
    return withScale(fromColumns(rotate(axisOf(b, 0), a), rotate(axisOf(b, 1), a),
                                 rotate(axisOf(b, 2), a)), scale);
}
V nodeBasis(int id) {
    const auto &fields = nodes[id].v;
    V b = basisOf(fields[P_rotation]);
#if WITH_ACTOR_MATH || WITH_LABEL3 || WITH_BILLBOARDS || WITH_MOVING_COPIES
    V scale = fields[P_uniform_scale];
    if (scale.t) return withScale(b, scale.real());
#endif
    return b;
}
// Bodies and fixed meshes already have world-space poses. Use the same
// parent rule when converting in either direction, including reparenting.
static bool inheritsPose(int id) {
    return (defs[nodes[id].def].kind == K_Node3D || defs[nodes[id].def].kind == K_Camera3D ||
            defs[nodes[id].def].meshMotion ||
            defs[nodes[id].def].kind == K_SpringArm3D ||
            defs[nodes[id].def].kind == K_ReflectionProbe ||
#if WITH_BILLBOARDS
            billboardIndex[nodes[id].def] ||
#endif
#if WITH_LABEL3
            defs[nodes[id].def].kind == K_Label3D ||
#endif
#if WITH_DECALS
            defs[nodes[id].def].kind == K_Decal ||
#endif
#if WITH_VEHICLES
            defs[nodes[id].def].kind == K_VehicleWheel3D ||
#endif
#if WITH_AUDIO
            defs[nodes[id].def].kind == K_AudioStreamPlayer3D ||
            defs[nodes[id].def].kind == K_AudioListener3D ||
#endif
            defs[nodes[id].def].kind == K_Marker3D);
}
V transformAt(int id, bool global) {
    const Node *tree = nodes;
    V p = tree[id].v[P_position], r = nodeBasis(id);
    while (global && id && inheritsPose(id) && !truth(tree[id].v[P_top_level])) {
        id = nodes[id].parent;
        if (!id || defs[nodes[id].def].kind < K_Node3D)
            break;
        V origin = tree[id].v[P_position], rot = nodeBasis(id);
#if WITH_MOVING_COPIES
        if (!rot.i && !rot.x && !rot.y && !rot.z) {
            p.x += origin.x;
            p.y += origin.y;
            p.z += origin.z;
            continue;
        }
#endif
        p = composeBasis(rot, p);
        p.x += origin.x;
        p.y += origin.y;
        p.z += origin.z;
        r = composeBasis(rot, r);
    }
    return makeTransform(r, p);
}

// Invert an orthogonal basis with positive uniform scale. The transposed
// unit axes are the inverse rotation, with scale applied only once.
V inverseBasis(V basis) {
    float scale = basisScale(basis);
    basis.i = 0;
    V x = axisOf(basis, 0), y = axisOf(basis, 1), z = axisOf(basis, 2);
    V rotation = fromColumns(vec3(x.x,y.x,z.x), vec3(x.y,y.y,z.y), vec3(x.z,y.z,z.z));
    return withScale(rotation, 1.f / scale);
}
static V parentLocal(int id, V world) {
    int parent = nodes[id].parent;
    if (!parent || defs[nodes[parent].def].kind < K_Node3D || !inheritsPose(id))
        return world;
    V t = transformAt(parent, true);
    V inverse = inverseBasis({BASIS, t.i, t.rx, t.ry, t.rz});
    V p = composeBasis(inverse, vec3(world.x - t.x, world.y - t.y, world.z - t.z));
    if (world.t == VEC3) return p;
    return makeTransform(composeBasis(inverse, {BASIS, world.i, world.rx, world.ry, world.rz}), p);
}
#endif
