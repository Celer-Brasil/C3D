// APP1 calls Bullet in-process. The bridge commands use the same Q16.16
// boundary and body numbering as the scripted physics profile.

extern "C" uint32_t core_world(void *, int32_t, int32_t);
extern "C" void c3dSetPoseF(int, float, float, float, float, float, float);
extern "C" void c3dSetVelF(int, float, float, float, float, float, float);
extern "C" uint32_t c3dSampleF(int, float *, float *, float *, float *);
extern "C" int c3dSweepF(int, float, float, float, int, float *, float *);
extern "C" bool rasterInit();
#ifdef C3D_WHEEL_FIT
extern "C" float rasterTreadLift(unsigned, const float*, const float*, const float*, float, float);
extern "C" float rasterMeshClearance(int, const float *, const float *, float *);
#endif
extern "C" bool rasterTouched(int, int, int, int);
#ifdef APP_WIDE_MESHES
extern "C" void rasterVisibleMask64(uint64_t);
#endif
#if WITH_OCEAN
extern "C" void rasterOcean(bool, float, float);
float oceanTime, oceanStorm;
#endif
#if WITH_SWAY
extern "C" void rasterSway(uint64_t);
#endif
#if WITH_STATIC_LAYER
extern "C" void rasterStaticLayer(uint64_t);
#endif
#if WITH_ATMOSPHERE
extern "C" void rasterAtmosphere(bool, float, float, float, float, float, float, float,
                                 int, float, bool, int, int, int, float, float, uint16_t);
void updateAtmosphere();
#endif
extern "C" float sinf(float), cosf(float), atan2f(float, float), asinf(float), sqrtf(float);
#if WITH_ASTAR
#include "astar.h"
#endif
#if WITH_SKY
extern "C" void rasterSky(const uint32_t*, float, uint32_t, float);
#endif
#if WITH_LIVE_SUN
extern "C" void rasterSun(int, float, float, float, unsigned);
#endif
#ifdef APP_TERRAIN_WORDS
extern "C" void rasterTerrainWords(const unsigned *);
#elif defined(APP_WIDE_TERRAIN)
extern "C" void rasterHighTerrain(unsigned);
#endif
#if WITH_DECALS
extern "C" bool rasterDecal(int, const float*, const uint32_t*, const uint8_t*, unsigned);
#endif
#if WITH_LAMPS
extern "C" void rasterLights(const float*, unsigned);
#if WITH_OMNI_RANGE
extern "C" void rasterOmni(int, float, float, float, float);
extern "C" void rasterSpot(int, float, float, float, float, float, float);
#endif
#endif
extern "C" bool rasterSet(int, int);
extern "C" void rasterCamera(const float *);
extern "C" uint32_t rasterDraw(CelerAppFrame *, int *, uint32_t *);
constexpr int BODY_COUNT = sizeof(bodies) / sizeof(*bodies) - 1;
constexpr int CONTACT_WORDS = (BODY_COUNT + 31) / 32;
struct BodyState {
    int id;
    V p, r, v, w;
    float mass;
    bool frozen, sleeping;
#if WITH_PHYSICS_MODES
    bool removed;
#endif
    unsigned disabled, overlap[CONTACT_WORDS];
    int contacts;
#if WITH_INTEGRATE
    int layer, flags;
#endif
};
BodyState states[BODY_COUNT + 1];
// Body kinds are fixed at export. Include reserved pool slots so activation
// by an earlier integrator is visible to later slots in the same step.
SlotSet<BODY_COUNT + 1> rigidSlots;
int byDef[DEF_COUNT], bodyFor[MAX_NODES + 1];
// Large levels can contain hundreds of stationary areas. Keep the per-step
// scan contiguous and avoid fetching their shapes and transforms from PSRAM.
enum SyncMode : uint8_t { Idle, Once, Continuous };
SyncMode bodySync[BODY_COUNT + 1];
void requestBodySync(int id, bool shapes) {
    if (!id || bodyFor[id] < 0)
        return;
    int i = bodyFor[id];
    // For a large static compound this word is a dirty flag. Read the
    // authored switches only when attaching or rebuilding its children.
    if (shapes && states[i].id == id && bodies[i].count > 32)
        states[i].disabled = 1;
    if constexpr (BODY_COUNT > 32) {
        if (bodySync[i] == Idle)
            bodySync[i] = Once;
    }
}
#if WITH_RIG
bool loadMotion();
#endif
bool hits[MAX_NODES + 1], worldActive;
int camera;
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
// is_colliding() needs only one witness. A positive hit on an unchanged
// static body remains true even if another body moves into the probe.
// Never cache a miss, a dynamic hit, or the identity of the nearest hit.
struct StaticHit {
    int gen, parent, slot;
    V origin, rotation, target, parentOrigin, parentRotation;
};
StaticHit staticHits[8];
void invalidateHits(int slot) {
    for (auto &h : staticHits)
        if (slot < 0 || h.slot == slot)
            h.gen = 0;
}
#endif
// Adjacent probes share pivots. Keep the exact trigonometric results for
// each axis, including the sign of zero and the target's cosf approximation.
struct RotationAxis {
    uint32_t key;
    float c, s;
    void set(float angle) {
        uint32_t bits;
        __builtin_memcpy(&bits, &angle, sizeof(bits));
        if (key == bits && (c != 0 || s != 0))
            return;
        key = bits;
        c = cosf(angle);
        s = sinf(angle);
    }
};
V rotate(V v, V r) {
    static RotationAxis rx, ry, rz;
    rz.set(r.z);
    float c = rz.c, s = rz.s;
    float x = v.x * c - v.y * s, y = v.x * s + v.y * c;
    rx.set(r.x);
    c = rx.c;
    s = rx.s;
    float z = y * s + v.z * c;
    y = y * c - v.z * s;
    ry.set(r.y);
    c = ry.c;
    s = ry.s;
    return vec3(x * c + z * s, y, z * c - x * s);
}
int world(int op, int arg = 0) {
    return int32_t(core_world(nullptr, op, arg));
}
void send(int op, int arg = 0) {
    if (!error && !world(op, arg)) {
#if APP_PROFILE
        if (screen && screen->log) {
            TextBuffer<96> b{};
            b.put("APP1 failed op=");
            b.digits(op & 255);
            b.put(" slot=");
            b.digits(op >> 8);
            b.put(" peak=");
            b.digits(world(255));
            screen->log(b.b);
        }
#endif
        fail(70);
    }
}
int32_t fixedCoord(float x) {
    if (!(x >= -32768 && x < 32768)) {
        fail(71);
        return 0;
    }
    float f = x * 65536.f;
    int i = int(f);
    return i + (f - i >= .5f) - (f - i < -.5f);
}
void put(int reg, float x) {
    send(32 + reg, fixedCoord(x));
}
void vector(int reg, V v) {
    put(reg, v.x);
    put(reg + 1, v.y);
    put(reg + 2, v.z);
}
void pose(V p, V r) {
    vector(0, p);
    vector(3, r);
}
float scalar(int op) {
    return float(world(op)) * (1.f / 65536);
}
V read3(int op) {
    return vec3(scalar(op), scalar(op + 1), scalar(op + 2));
}
bool childDisabled(int slot, int child) {
    if (!child)
        return false;
    int id = nodes[states[slot].id].first;
    while (id && nodes[id].def != child)
        id = nodes[id].next;
    return id && truth(nodes[id].v[P_disabled]);
}
unsigned disabledShapes(int slot) {
    const auto &b = bodies[slot];
    // Only authored CollisionShape children can be disabled individually.
    if (b.count > 32)
        return 0;
    unsigned mask = 0;
    for (int i = 0; i < b.count; i++) {
        if (childDisabled(slot, colliders[b.first + i].def))
            mask |= 1u << i;
    }
    return mask;
}
#if WITH_HULL_INDEX
extern "C" void c3dIndexHull(unsigned, const uint16_t *);
#endif
#if WITH_GRID_BOXES
extern "C" void c3dTagGridBox(unsigned, int);
#endif
#if WITH_AUTO_CENTER
bool automaticCenter(int i, Triple &center) {
    const auto &b = bodies[i];
    // Uniform density. Work in node space, before Bullet recenters the
    // children. Recompute only on configuration changes, never per step.
    Triple sum{};
    float total = 0;
    constexpr float pi = 3.14159265f;
    for (int j = 0; j < b.count; j++) {
        if (states[i].disabled & (1u << j))
            continue;
        const auto &shape = colliders[b.first + j];
        const auto h = shape.half;
        float volume;
        switch (shape.kind) {
        case 1: volume = 8 * h.x * h.y * h.z; break;
        case 2: volume = (4 * pi / 3) * h.x * h.x * h.x; break;
        case 3: volume = pi * h.x * h.x * (h.y + (4.f / 3) * h.x); break;
        case 4: volume = 2 * pi * h.x * h.x * h.y; break;
        default:
            // A hull's centroid cannot be inferred from its bounding box.
            return false;
        }
        total += volume;
        sum.x += volume * shape.pos.x;
        sum.y += volume * shape.pos.y;
        sum.z += volume * shape.pos.z;
    }
    if (total <= 0)
        return false;
    center = {sum.x / total, sum.y / total, sum.z / total};
    return true;
}
#endif
void configureMass(int i, int flags) {
    const auto &b = bodies[i];
    Triple center = b.center;
#if WITH_AUTO_CENTER
    if (b.kind == 1 && !(flags & 1) && automaticCenter(i, center))
        flags |= 1;
#endif
    vector(0, center);
    vector(3, b.inertia);
    send((i << 8) + 133, flags);
}
#if WITH_INDEXED_MESH
extern "C" int c3dAttachMesh(unsigned, const int32_t *);
#endif
void attach(int i, bool replace) {
    const auto &b = bodies[i];
    auto &s = states[i];
    const int base = i << 8;
    s.disabled = disabledShapes(i);
    auto disabled = [&](int j) {
        return b.count > 32 ? childDisabled(i, colliders[b.first + j].def)
                            : bool(s.disabled & (1u << j));
    };
    if (replace) {
        put(16, b.friction);
        put(17, b.bounce);
        int count = 0;
        for (int j = 0; j < b.count; j++)
            count += !disabled(j);
        send(base + 144, count);
    }
    for (int j = 0; j < b.count && !error; j++) {
        if (disabled(j))
            continue;
        const auto &shape = colliders[b.first + j];
        pose(shape.pos, shape.rot);
        vector(21, shape.half);
        send(93, shape.index);
        if (shape.kind == 6)
            send(92, shape.meshMode);
#if WITH_INDEXED_MESH
        if (shape.kind==6 && shape.points) {
            if (!c3dAttachMesh(i,vertices + shape.offset)) fail(70);
            continue;
        }
#endif
        if (shape.points) {
            send(base + 103, shape.points);
            const int32_t *v = vertices + shape.offset;
            for (int k = 0; k < shape.points; k++, v += 3) {
                send(57, v[0]);
                send(58, v[1]);
                send(59, v[2]);
                send(base + 104);
            }
        }
        send(base + 4, shape.kind);
#if WITH_GRID_BOXES
        if (!error && shape.kind == 1 && shape.offset)
            c3dTagGridBox(i, shape.offset);
#endif
#if WITH_HULL_INDEX
        if (!error && shape.kind == 5)
            c3dIndexHull(i, supportIndex(shape.offset));
#endif
    }
    if (!error && !b.kind && b.count >= 64 && def(s.id).kind == K_GridMap)
        send(base + 249);
    if (replace || (b.massFlags & ~6) || b.inertia.x || b.inertia.y || b.inertia.z
#if WITH_AUTO_CENTER
        || b.kind == 1
#endif
    ) {
#if WITH_INTEGRATE
        configureMass(i, s.flags);
#else
        configureMass(i, b.massFlags);
#endif
    }
}
#if WITH_CHARACTER
struct SlideState {
    V floor, wall, ceiling, anchor, platformVelocity;
    int count, platform;
};
SlideState slides[BODY_COUNT + 1];
#endif
void registerBody(int i, int id) {
    const auto &b = bodies[i];
    auto &s = states[i];
    s = {};
    s.id = id;
    bodyFor[s.id] = i;
    if constexpr (BODY_COUNT > 32)
        bodySync[i] = b.kind == 0 || b.kind == 3 ? Once : Continuous;
    const auto &d = def(s.id);
    auto &v = nodes[s.id].v;
    int base = i << 8;
    s.p = v[P_position];
    s.r = v[P_rotation];
    s.mass = b.mass;
#if WITH_INTEGRATE
    s.flags = b.massFlags;
    s.layer = d.layer;
#endif
    s.v = v[P_linear_velocity];
    s.w = v[P_angular_velocity];
    pose(s.p, s.r);
    send(63, 0); // Clear material flags left by earlier commands.
    send(38, b.kind);
    put(7, b.mass);
    send(40, d.layer);
    send(41, d.mask);
    put(10, b.gravityScale);
    put(11, b.linear);
    put(12, b.angular);
    send(45, b.ccd);
    send(46, b.locked);
    send(47, b.canSleep);
    put(16, b.friction);
    put(17, b.bounce);
    vector(18, b.gravity);
    int reserve = !b.kind && b.count > 32 && b.count <= 16384 ? b.count : 0;
    send(base + 3, 3 | (reserve << 8));
#ifdef WITH_AREA_GUARDS
    if (areaMasks[i] != ~0u)
        send(base + 250, int32_t(areaMasks[i]));
#endif
    send(base + 2);
    attach(i, false);
    if (b.kind == 1) {
        pose(s.v, s.w);
        send(base + 5);
    }
    worldActive = true;
}
#if APP_JOINTS
#include "joints.h"
#endif
void removeInstance(int id) {
#if APP_JOINTS
    releaseJoints(id);
#endif
    int slot = bodyFor[id];
    if (slot < 0 || states[slot].id != id)
        return;
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
    invalidateHits(slot);
#endif
    send((slot << 8) + 9);
    bodyFor[id] = -1;
    if constexpr (BODY_COUNT > 32)
        bodySync[slot] = Idle;
    states[slot] = {};
#if WITH_COMPOSITION
    worldActive = false;
#endif
    for (int j = 0; j < BODY_COUNT; ++j) {
#if WITH_COMPOSITION
        worldActive |= states[j].id != 0;
#endif
        if (states[j].overlap[slot / 32] & (1u << (slot % 32))) {
            states[j].overlap[slot / 32] &= ~(1u << (slot % 32));
            emit(states[j].id, S_body_exited, {node(id)});
        }
#if WITH_CHARACTER
        if (slides[j].platform == slot + 1)
            slides[j].platform = 0;
#endif
    }
}
#if WITH_POOL
void addInstance(int id) {
    if (!spatialMeta[nodes[id].def].pooled)
        return;
    int slot = -1;
    for (int i = 0; i < BODY_COUNT; ++i) {
        if (bodies[i].def != nodes[id].def)
            continue;
        int old = states[i].id;
        if (!old) {
            slot = i;
            break;
        }
        if (nodes[old].queued) {
            slot = i;
            break;
        }
        if (slot < 0 || nodes[old].gen < nodes[states[slot].id].gen)
            slot = i;
    }
    if (!worldActive || slot < 0 ||
        (states[slot].id && !nodes[states[slot].id].queued && !recycleInstances)) {
        fail(86);
        return;
    }
    if (int old = states[slot].id) {
        nodes[old].queued = true;
        removeInstance(old);
    }
    registerBody(slot, id);
}
#endif
#if WITH_VEHICLES
#include "vehicles.h"
#endif
#if WITH_COMPOSITION
#include "composition.h"
#endif
void openWorld() {
#if WITH_OCEAN
    oceanTime = oceanStorm = 0.f;
#endif
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
    invalidateHits(-1);
#endif
#if WITH_CHARACTER
    for (auto &s : slides)
        s = {};
#endif
    worldActive = false;
    camera = 0;
    for (auto &id : byDef)
        id = 0;
    for (auto &s : states)
        s = {};
    if constexpr (BODY_COUNT > 32)
        for (auto &mode : bodySync)
            mode = Idle;
    for (int i = 1; i <= high; i++) {
        bodyFor[i] = -1;
        hits[i] = false;
        int d = nodes[i].def;
        if (!d)
            continue;
#if WITH_COMPOSITION
        // The new root has a parent but has not received _ready yet.
        // Unattached PackedScenes must stay dormant across scene changes.
        int ancestor = i;
        while (ancestor && ancestor != viewportRoot)
            ancestor = nodes[ancestor].parent;
        if (!ancestor)
            continue;
#endif
        byDef[d] = i;
        if (spatialMeta[d].camera)
            camera = i;
    }
    if (!loadVertices() || !loadColliders()
#if WITH_RIG
        || !loadMotion()
#endif
    ) {
        fail(78);
        return;
    }
    send(0);
#if APP_JOINTS
    for (auto &j : jointBindings) j = {};
#endif
    for (int i = 0; i < BODY_COUNT && !error; i++) {
        const auto &b = bodies[i];
        rigidSlots.set(i, b.kind == 1);
        if (int id = byDef[b.def])
            registerBody(i, id);
    }
#if APP_JOINTS
    openJoints();
#endif
#if WITH_VEHICLES
#if WITH_COMPOSITION
    for (auto &wheel : wheels) wheel = {};
#endif
    openVehicles();
#endif
    if (worldActive && !rasterInit())
        fail(72);
}
void syncBody(int i) {
    auto &s = states[i];
    const auto &b = bodies[i];
    auto &v = nodes[s.id].v;
    int base = i << 8;
#if WITH_PHYSICS_MODES
    // Only PROCESS_MODE_DISABLED changes physics membership. In particular
    // WHEN_PAUSED bodies still fall when the game is running.
    int mode = effectiveMode(s.id) == Disabled ? v[P_disable_mode].num() : KeepActive;
    if (s.removed != (mode == Remove)) {
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
        invalidateHits(i);
#endif
        s.removed = mode == Remove;
        send(base + 185, s.removed ? -1 : 0);
    }
    if (s.removed) return;
#endif
    if (disabledShapes(i) != s.disabled) {
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
        invalidateHits(i);
#endif
        attach(i, true);
    }
    if (b.kind == 1) {
#if WITH_INTEGRATE
        int layer=v[P_collision_layer].num();
        if (layer!=s.layer) {
            send(40,layer);
            send(41,def(s.id).mask);
            send(base+96);
            s.layer=layer;
        }
        int flags=(b.massFlags&~(7<<6)) | (truth(v[P_axis_lock_angular_x])<<6)
                | (truth(v[P_axis_lock_angular_y])<<7) | (truth(v[P_axis_lock_angular_z])<<8);
        if (s.flags!=flags) {
            configureMass(i, flags);
            s.flags=flags;
        }
#endif
        bool freeze = truth(v[P_freeze]);
#if WITH_PHYSICS_MODES
        if (mode == MakeStatic && !s.frozen) {
            // MAKE_STATIC discards momentum. KEEP_ACTIVE and REMOVE retain it.
            pose(vec3(), vec3());
            send(base + 5);
        }
        freeze |= mode == MakeStatic;
#endif
        if (s.mass != v[P_mass].real() || s.frozen != freeze) {
            s.mass = v[P_mass].real();
            s.frozen = freeze;
            put(7, s.mass);
            send(38, !freeze);
            send(base + 101);
            put(10, b.gravityScale);
            vector(18, b.gravity);
            send(base + 97);
        }
        if (s.sleeping != truth(v[P_sleeping])) {
            s.sleeping = truth(v[P_sleeping]);
            send(base + 98, s.sleeping);
        }
    }
    if (!equal(s.p, v[P_position]) || !equal(s.r, v[P_rotation])) {
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
        invalidateHits(i);
#endif
        s.p = v[P_position];
        s.r = v[P_rotation];
        c3dSetPoseF(i, s.p.x, s.p.y, s.p.z, s.r.x, s.r.y, s.r.z);
    }
    if (b.kind == 1 && !s.frozen &&
        (!equal(s.v, v[P_linear_velocity]) || !equal(s.w, v[P_angular_velocity]))) {
        s.v = v[P_linear_velocity];
        s.w = v[P_angular_velocity];
        c3dSetVelF(i, s.v.x, s.v.y, s.v.z, s.w.x, s.w.y, s.w.z);
    }
}
void sample(int i) {
    auto &s = states[i];
    auto &v = nodes[s.id].v;
    float pos[3]{}, quat[4]{}, vel[3]{}, ang[3]{};
    uint32_t dirty = c3dSampleF(i, pos, quat, vel, ang);
    v[P_sleeping] = boolean(s.sleeping = !(dirty & 16));
    if (dirty & 1)
        v[P_position] = s.p = vec3(pos[0], pos[1], pos[2]);
    if (dirty & 2) {
        float x = quat[0], y = quat[1], z = quat[2], t = quat[3];
        float pitch = 2 * (t * x - y * z);
        s.r = vec3(asinf(pitch > 1    ? 1
                         : pitch < -1 ? -1
                                      : pitch),
                   atan2f(2 * (x * z + t * y), 1 - 2 * (x * x + y * y)),
                   atan2f(2 * (x * y + t * z), 1 - 2 * (x * x + z * z)));
        v[P_rotation] = s.r;
    }
    if (dirty & 4)
        v[P_linear_velocity] = s.v = vec3(vel[0], vel[1], vel[2]);
    if (dirty & 8)
        v[P_angular_velocity] = s.w = vec3(ang[0], ang[1], ang[2]);
}
void monitor(int i) {
    auto &s = states[i];
    unsigned mask[CONTACT_WORDS]{};
    int points = 0;
    for (int j = 0;; j++) {
        unsigned word = world((i << 8) + 146, j);
        if (!word)
            break;
        int other = int(word & 2047) - 1;
        if (other < 0 || other >= BODY_COUNT) {
            fail(73);
            return;
        }
        if (bodies[other].kind == 3 ||
            (bodies[i].kind == 3 && !(def(s.id).mask & def(states[other].id).layer)))
            continue;
        mask[other / 32] |= 1u << (other % 32);
        points += int32_t(word) < 0 ? world((i << 8) + 132) : int(word >> 27);
    }
    s.contacts = lo(points, bodies[i].maxContacts);
    // Publish all words before invoking listeners. A listener may remove a body.
    unsigned changed[CONTACT_WORDS];
    for (int w = 0; w < CONTACT_WORDS; ++w) {
        changed[w] = s.overlap[w] ^ mask[w];
        s.overlap[w] = mask[w];
    }
    for (int w = 0; w < CONTACT_WORDS; ++w)
        for (unsigned bits = changed[w]; bits; bits &= bits - 1) {
            int bit = __builtin_ctz(bits), j = w * 32 + bit;
            emit(s.id, (mask[w] & (1u << bit)) ? S_body_entered : S_body_exited, {node(states[j].id)});
        }
}
extern "C" int c3dRayProbe(const int32_t *, int32_t, int, int);
#if WITH_RAY_HITS
// Bullet reuses its scratch for every query. Keep the fields on the sensor,
// even if a script runs more queries before reading them.
struct RaySnapshot {
    int owner, collider, generation, shape, face;
    Triple point, normal;
};
RaySnapshot &raySnapshot(int id) {
#if STATIC_RAYS
    static RaySnapshot results[STATIC_RAYS + 1];
    auto &r = results[rayIndex[nodes[id].def]];
#else
    static RaySnapshot results[MAX_NODES + 1];
    auto &r = results[id];
#endif
    if (r.owner != nodes[id].gen)
        r = {nodes[id].gen, 0, 0, 0, -1, {}, {}};
    return r;
}
Triple rayVector(int k) {
    constexpr float unit = 1.f / 65536;
    return {world(14, k) * unit, world(14, k + 1) * unit, world(14, k + 2) * unit};
}
#endif
void raycast(int id, bool force = false) {
    auto &n = nodes[id];
    auto &m = spatialMeta[n.def];
    // A disabled sensor still retains the result of a forced update.
    if (!force && !truth(n.v[P_enabled])) {
#if WITH_FORCE_RAY
        if (def(id).kind == K_RayCast3D) return;
#endif
        hits[id] = false;
        return;
    }
    hits[id] = false;
    int parent = n.parent;
    while (parent && bodyFor[parent] < 0)
        parent = nodes[parent].parent;
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
    auto &h = staticHits[id % 8];
    auto &a = nodes[parent].v;
    // gen identifies the node and its immutable shape, mask and flags.
    // An intermediate pivot may rotate independently of the body.
    if (
#if WITH_INTEGRATE
        parent == n.parent &&
#endif
        h.gen == n.gen && h.parent == parent && equal(h.origin, n.v[P_position]) &&
        equal(h.rotation, n.v[P_rotation]) && equal(h.target, n.v[P_target_position]) &&
        (!parent || (equal(h.parentOrigin, a[P_position]) && equal(h.parentRotation, a[P_rotation])))) {
        hits[id] = true;
        return;
    }
    h.gen = 0;
#endif
    // All operands are already Vector3. Avoid Variant arithmetic and
    // displacing a pivot's cached trigonometry with identity rotations.
    auto sum = [](const V &a, const V &b) { return vec3(a.x + b.x, a.y + b.y, a.z + b.z); };
    auto turn = [](const V &v, const V &r) {
        return r.x || r.y || r.z ? rotate(v, r) : v;
    };
    V p = n.v[P_position], v = turn(n.v[P_target_position], n.v[P_rotation]);
#if WITH_INTEGRATE || WITH_FORCE_RAY || WITH_RAY_HITS
    // Ray children of animated pivots must follow the script's heading.
    for (int k=n.parent;k && k!=parent && def(k).kind==K_Node3D;k=nodes[k].parent) {
        V rot = nodeBasis(k);
        p = sum(nodes[k].v[P_position], scaledPoint(turn(p, rot), basisScale(rot)));
        v = scaledPoint(turn(v, rot), basisScale(rot));
    }
#endif
    if (parent) {
        auto &a = nodes[parent].v;
        p = sum(a[P_position], turn(p, a[P_rotation]));
        v = turn(v, a[P_rotation]);
        if (m.exclude)
            send((bodyFor[parent] << 8) + 125);
    }
    V end = sum(p, v);
    int collider = 0;
#if WITH_CAST
    if (m.shape >= 0) {
        pose(p, end);
        send(38, def(id).mask);
        send(39, -1);
        send(40, m.flags);
        send(41, m.shape);
        vector(10, m.half);
        V rot = n.v[P_rotation];
        if (parent)
            rot = composeBasis(basisOf(nodes[parent].v[P_rotation]), basisOf(rot));
        vector(13, rot);
        put(16, m.margin);
        send(49, 1);
        send(50, 0);
        hits[id] = world(126, 3) > 0;
#if !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
        if (hits[id]) collider = world(127, 0);
#endif
    } else
#endif
    {
        const int32_t points[] = {fixedCoord(p.x), fixedCoord(p.y), fixedCoord(p.z),
                                  fixedCoord(end.x), fixedCoord(end.y), fixedCoord(end.z)};
        if (!error) collider = c3dRayProbe(points, def(id).mask, m.flags, WITH_RAY_HITS ? 0 : id);
        hits[id] = collider > 0;
#if WITH_RAY_HITS
        auto &r = raySnapshot(id);
        if (hits[id]) {
            if (collider > BODY_COUNT || !states[collider - 1].id) {
                fail(93);
                return;
            }
            int other = states[collider - 1].id;
            r = {n.gen, other, nodes[other].gen, world(128), rayFaceIndex ? world(129) : -1,
                 rayVector(0), rayVector(3)};
        } else {
            // Godot keeps the last point and normal on a miss.
            r.collider = r.generation = r.shape = 0;
            r.face = -1;
        }
#endif
    }
#if WITH_CAST && !FRAME_RAYS && !WITH_RAY_HITS && !WITH_FORCE_RAY
    if (hits[id]) {
        int slot = collider - 1;
        if (slot >= 0 && slot < BODY_COUNT && bodies[slot].kind == 0)
            h = {n.gen, parent, slot, n.v[P_position], n.v[P_rotation], n.v[P_target_position],
                 a[P_position], a[P_rotation]};
    }
#endif
}
#if APP_PROFILE
#if WITH_CHARACTER
void reportMotion() {
    for (int i = 0; i < BODY_COUNT; i++) {
        int id = states[i].id;
        if (!id || !nodes[id].script || (def(id).kind != K_CharacterBody3D && def(id).kind != K_RigidBody3D))
            continue;
        TextBuffer<144> b{};
        auto position = [&](V p) {
            b.digits(roundToInt(1000 * p.x));
            b.put(",");
            b.digits(roundToInt(1000 * p.y));
            b.put(",");
            b.digits(roundToInt(1000 * p.z));
        };
        b.put("APP1 body=");
        b.digits(i);
        b.put(" mm=");
        position(nodes[id].v[P_position]);
        b.put(" ground=");
        if (def(id).kind == K_CharacterBody3D)
            b.digits(truth(slides[i].floor));
        else {
            int probe = nodes[id].first;
            while (probe && def(probe).kind != K_ShapeCast3D)
                probe = nodes[probe].next;
            b.digits(probe ? int(hits[probe]) : -1);
        }
        if (camera) {
            b.put(" camera=");
            position(nodes[camera].v[P_position]);
        }
#if WITH_INTEGRATE
        int rigid = 0, unlocked = 0;
        for (const auto &state : states) {
            int body = state.id;
            if (!body || def(body).kind != K_RigidBody3D || !nodes[body].inside)
                continue;
            ++rigid;
            if (!(state.flags & (7 << 6))) ++unlocked;
        }
        b.put(" rigid=");
        b.digits(rigid);
        b.put(" unlocked=");
        b.digits(unlocked);
#endif
        screen->log(b.b);
        break;
    }
}
#endif
struct FrameStats {
    uint32_t start, frames, total, solver, physics, raster, steps, push, queries, pull;
    uint32_t painted, partial, dual, expanded, kcycles[3], ui;
    uint32_t submitted, visible, dropped, peakSubmitted, peakVisible;
    void report(uint32_t elapsed) {
        TextBuffer<144> b{};
        auto field = [&](const char *key, uint32_t value) {
            b.put(key);
            b.digits(value / frames);
        };
        b.put("APP1 fps_x100=");
        b.digits(frames * 100000u / elapsed);
        field(" us=", total);
        field(" solver=", solver);
        field(" sync=", physics - solver);
        field(" draw=", raster);
        field(" other=", total - physics - raster);
        b.put(" hz_x100=");
        b.digits(steps * 100000u / elapsed);
#if WITH_POOL
        int active = 0;
        for (int i = 0; i < BODY_COUNT; ++i)
            active += states[i].id && spatialMeta[bodies[i].def].pooled;
        b.put(" live=");
        b.digits(active);
#endif
        b.put(" peak=");
        b.digits(world(255));
        screen->log(b.b);
        b = {};
#ifdef C3D_PROFILE_STEPS
        // Nested times. Iteration is part of constraints, both are already
        // included in the enclosing world step reported as solver.
        b.put("APP1 bullet");
        field(" collision=", world(252, 2));
        field(" constraints=", world(252, 3));
        field(" iteration=", world(252, 4));
        field(" rows=", world(252, 5));
        b.put(" ms=");
        b.digits(start);
        screen->log(b.b);
        world(252, -1);
        b = {};
#endif
        b.put("APP1 split");
        field(" push=", push);
        field(" query=", queries);
        field(" pull=", pull);
        field(" ui=", ui);
        field(" steps_x100=", steps * 100u);
        b.put(" painted=");
        b.digits(painted);
        b.put(" partial=");
        b.digits(partial);
        b.put(" frames=");
        b.digits(frames);
        b.put(" redraw_x100=");
        b.digits(painted * 100000u / elapsed);
        b.put(" ms=");
        b.digits(start);
        screen->log(b.b);
        b = {};
        b.put("APP1 triangles");
        field(" submitted=", submitted);
        field(" visible=", visible);
        b.put(" peak_submitted=");
        b.digits(peakSubmitted);
        b.put(" peak_visible=");
        b.digits(peakVisible);
        b.put(" dropped=");
        b.digits(dropped);
        b.put(" ms=");
        b.digits(start);
        screen->log(b.b);
        b = {};
        b.put("APP1 raster dual=");
        b.digits(dual);
        b.put(" expanded=");
        b.digits(expanded);
        field(" pose_kcy=", kcycles[0]);
        field(" geo_kcy=", kcycles[1]);
        field(" paint_kcy=", kcycles[2]);
        b.put(" ms=");
        b.digits(start);
        screen->log(b.b);
        *this = {};
    }
} stats;
#endif
extern "C" void c3dContactCandidates(unsigned *, unsigned);
void notifyContacts() {
    if constexpr (BODY_COUNT > 32) {
        // Visit the union in slot order. An absent manifold must still
        // deliver body_exited and clear the previous contact count once.
        static unsigned previous[CONTACT_WORDS];
        unsigned current[CONTACT_WORDS]{};
        c3dContactCandidates(current, BODY_COUNT);
        for (int w = 0; w < CONTACT_WORDS; ++w) {
            unsigned bits = current[w] | previous[w];
            previous[w] = current[w];
            for (; bits; bits &= bits - 1) {
                int i = w * 32 + __builtin_ctz(bits);
                if (states[i].id && bodies[i].monitor)
                    monitor(i);
            }
        }
        return;
    }
    for (int i = 0; i < BODY_COUNT; i++)
        if (states[i].id && bodies[i].monitor)
            monitor(i);
}
#if WITH_INTEGRATE
// PhysicsDirectBodyState3D values are borrowed only for this callback.
// Keep all node writes in the normal synchronization pass, after the
// contact manifolds of every integrator have been read.
static int integrating, directSlot;
void integrateBodies() {
    rigidSlots.each([](int i) {
        int id=states[i].id;
#if WITH_PHYSICS_MODES
        if (id && effectiveMode(id) == Disabled && nodes[id].v[P_disable_mode].num() != KeepActive) return;
#endif
        if (!id || !(scriptTicks[nodes[id].script] & 4) || nodes[id].queued ||
            !nodes[id].inside || truth(nodes[id].v[P_freeze])) return;
        directSlot=i;
        integrating=nodes[id].gen;
        invoke(node(id),INTEGRATE_HOOK,{{BODY_STATE,integrating}});
        integrating=0;
    });
}
#endif
#ifdef APP_SPRING_ARMS
#include "spring_arm.h"
#endif
void simulate(bool lastStep) {
#if APP_PROFILE
    auto beforePush = screen->micros();
#endif
    if (!worldActive)
        return;
#if WITH_INTEGRATE
    integrateBodies();
#endif
#if WITH_PHYSICS_MODES
    if constexpr (BODY_COUNT > 32) {
        if (bodyModesChanged) {
            for (int i = 0; i < BODY_COUNT; ++i)
                if (states[i].id && bodySync[i] == Idle) bodySync[i] = Once;
            bodyModesChanged = false;
        }
    }
#endif
    for (int i = 0; i < BODY_COUNT; i++) {
        if constexpr (BODY_COUNT > 32) {
            if (bodySync[i] == Idle)
                continue;
            if (bodySync[i] == Once)
                bodySync[i] = Idle;
        }
        if (states[i].id)
            syncBody(i);
    }
#if APP_PROFILE
    auto pushed = screen->micros();
    stats.push += pushed - beforePush;
#endif
#ifdef APP_SPRING_ARMS
    springSlots.each(updateArm);
#endif
    if (!FRAME_RAYS || lastStep)
        castSlots.each([](int i) {
            if (canProcess(i))
                raycast(i);
        });
#if APP_PROFILE
    auto begin = screen->micros();
    stats.queries += begin - pushed;
#endif
#if WITH_VEHICLES
    driveVehicles();
#endif
#if WITH_CONSTANT_FORCES
    // Bullet clears accumulated forces after a step. Reapply Godot's
    // persistent world-space vectors exactly once per physics tick.
    rigidSlots.each([](int i) {
#if WITH_PHYSICS_MODES
        if (states[i].removed) return;
#endif
        if (!states[i].id || states[i].frozen) return;
        const auto &v = nodes[states[i].id].v;
        V force = v[P_constant_force], torque = v[P_constant_torque];
        if (force.x || force.y || force.z) {
            vector(0, force);
            send((i << 8) + 8);
        }
        if (torque.x || torque.y || torque.z) {
            vector(3, torque);
            send((i << 8) + 12);
        }
    });
#endif
    send(1, TICKS);
#if APP_PROFILE
    auto solved = screen->micros();
    stats.solver += solved - begin;
#endif
    rigidSlots.each([](int i) {
#if WITH_PHYSICS_MODES
        if (states[i].removed) return;
#endif
        if (states[i].id && !states[i].frozen) {
            sample(i);
#ifdef C3D_TEST_BODY_SAMPLE
            C3D_TEST_BODY_SAMPLE(states[i]);
#endif
#ifdef DESPAWN_Y
            if (spatialMeta[bodies[i].def].pooled && states[i].p.y < DESPAWN_Y)
                nodes[states[i].id].queued = true;
#endif
        }
    });
#if WITH_VEHICLES
    sampleWheels();
#endif
#if APP_PROFILE
    stats.pull += screen->micros() - solved;
#endif
}
void setPose(int key, int value) {
    if (!rasterSet(key, value))
        fail(74);
}
void rigidPose(int k, V p, V r) {
    setPose(k + 33,
            (roundToInt(-p.z * 256) & 65535) | (unsigned(roundToInt(-p.x * 256)) << 16));
    setPose(k + 34, roundToInt(p.y * 1000));
    setPose(k + 35, roundToInt(r.y * 10430.37835f));
    setPose(k + 36, roundToInt(-r.x * 10430.37835f));
    setPose(k + 37, roundToInt(-r.z * 10430.37835f));
}
#if WITH_RIG
#include "rig.h"
#endif
#ifdef APP_COPY_MASK
#if WITH_MOVING_COPIES
extern "C" void rasterCopy(int, int, float, float, float, int, int, int, float);
#else
extern "C" void rasterCopy(int index, int slot, float x, float y, float z);
#endif
extern "C" void rasterCopyCount(int count);
#endif
void drawWorld(int *rect) {
#if WITH_SKY
    bool environmentActive = false;
    for (int id=1; id<=high; ++id)
        if (nodes[id].inside && skyOwner(nodes[id].def)) { environmentActive=true; break; }
    rasterSky(environmentActive ? skyColors[skyMaterial.i-1] : nullptr,
              sqrtf(skyEnergy), fogColor.i, environmentActive ? fogDensity : 0.f);
#endif
#ifdef APP_TERRAIN_WORDS
    unsigned words[APP_TERRAIN_WORDS]{};
    for (int id=1; id<=high; ++id) {
        unsigned index = terrainIds[nodes[id].def];
        if (!index || !nodes[id].inside) continue;
        int p=id;
        while (p && truth(nodes[p].v[P_visible])) p=nodes[p].parent;
        if (!p) words[(index-1) >> 5] |= 1u << ((index-1) & 31);
    }
    rasterTerrainWords(words);
#elif defined(APP_WIDE_TERRAIN)
    unsigned extra = 0;
    for (int id=1; id<=high; ++id) {
        unsigned bit = terrainHigh[nodes[id].def];
        if (!bit || !nodes[id].inside) continue;
        int p=id;
        while (p && truth(nodes[p].v[P_visible])) p=nodes[p].parent;
        if (!p) extra |= bit;
    }
    rasterHighTerrain(extra);
#endif
#if WITH_DECALS
    int decalCount = 0;
    for (int id=1; id<=high; ++id) {
        int slot = decalIndex[nodes[id].def];
        if (!slot || !nodes[id].inside) continue;
        int p=id;
        while (p && truth(nodes[p].v[P_visible])) p=nodes[p].parent;
        if (p) continue;
        const auto& spec = decalSpecs[slot-1];
        V t = transformAt(id,true);
        float pose[12] = {t.x,t.y,t.z};
        V r = basisOf(vec3(t.rx,t.ry,t.rz));
        for (int k=0; k<3; ++k) {
            V a = scaledPoint(axisOf(r,k), spec.inv[k]);
            pose[3+3*k]=a.x; pose[4+3*k]=a.y; pose[5+3*k]=a.z;
        }
        if (!rasterDecal(decalCount++, pose, spec.pixels, spec.fade, spec.mask)) {
            fail(75);
            return;
        }
    }
    rasterDecal(decalCount, nullptr, nullptr, nullptr, 0);
#endif
#ifdef APP_COPY_MASK
    int copies = 0;
#endif
    if (camera) {
#if WITH_BASIS
        // A camera may switch at runtime between an independent rig and
        // a socket on a moving body. Both the eye and aim are world-space.
        V pose = transformAt(camera, true);
        V eye = vec3(pose.x, pose.y, pose.z), angles = vec3(pose.rx, pose.ry, pose.rz);
#else
        V eye = nodes[camera].v[P_position], angles = nodes[camera].v[P_rotation];
#endif
        V fwd = rotate(vec3(0,0,-1), angles), right = rotate(vec3(1,0,0), angles);
        float view[] = {-eye.z, -eye.x, eye.y, -fwd.z, -fwd.x, fwd.y, -right.z, -right.x, right.y};
        rasterCamera(view);
#if WITH_LIVE_FOV
        float degrees=nodes[camera].v[P_fov].real();
        if (degrees > 0 && degrees < 180) {
            float angle=degrees*.00872664626f;
            float aspect=cameraLens[nodes[camera].def]<0 ? 1.f : 600.f/1024;
            setPose(14,roundToInt(500*aspect*cosf(angle)/sinf(angle)));
        }
#endif
    }
    MeshMask mask = 0;
#if WITH_LIVE_MESHES
    MeshMask liveHandled = 0;
#endif
#if WITH_OCEAN
    bool hasOcean = false;
#endif
#if WITH_SWAY
    MeshMask activeSway = 0;
#endif
#if WITH_STATIC_LAYER
    MeshMask activeStaticLayer = 0;
#endif
#if WITH_MESH_SCALE
    struct MeshPose { int scale; Triple pivot; };
    MeshPose poses[64]{};
#endif
#if WITH_LAMPS
    float power[LAMP_COUNT]{};
    unsigned shadows = 0;
#endif
    for (int id = 1; id <= high; id++) {
        if (!nodes[id].inside)
            continue;
#if WITH_OCEAN
        if (oceanFlags[nodes[id].def]) {
            int p = id;
            while (p && truth(nodes[p].v[P_visible])) p = nodes[p].parent;
            if (!p) hasOcean = true;
        }
#endif
        MeshMask meshes = spatialMeta[nodes[id].def].meshes;
#if WITH_LAMPS
        int slot = int(lampSlots[nodes[id].def]) - 1;
        if (!meshes && slot < 0)
            continue;
#else
        if (!meshes)
            continue;
#endif
#if WITH_POOL
        int owner = nodes[id].parent;
        while (owner && !spatialMeta[nodes[owner].def].pooled)
            owner = nodes[owner].parent;
        if (owner) {
            if (bodyFor[owner] < 0)
                continue;
            meshes <<= bodies[bodyFor[owner]].meshShift;
        }
#endif
        int p = id;
        while (p && truth(nodes[p].v[P_visible]))
            p = nodes[p].parent;
        if (!p) {
#if WITH_MESH_SCALE
            const auto &mesh = nodes[id];
            if (meshes && def(id).kind == K_MeshInstance3D && mesh.v[P_mesh_scale].t) {
                int scale = roundToInt(mesh.v[P_mesh_scale].real() * 1000);
                if (scale <= 0) continue;
                int source = ctzMask(spatialMeta[nodes[id].def].meshes);
                poses[ctzMask(meshes)] = {scale, meshPivot[source]};
            }
#endif
#ifdef APP_COPY_MASK
            if (meshes & APP_COPY_MASK) {
#if WITH_MOVING_COPIES
                V pos = def(id).meshMotion ? transformAt(id, true) : nodes[id].v[P_position];
                rasterCopy(copies++, ctzMask(meshes), -pos.z, -pos.x, pos.y,
                           roundToInt(-pos.rz * 10430.37835f), roundToInt(-pos.rx * 10430.37835f),
                           roundToInt(pos.ry * 10430.37835f), basisScale(pos));
#else
                V pos = nodes[id].v[P_position];
                rasterCopy(copies++, ctzMask(meshes), -pos.z, -pos.x, pos.y);
#endif
            }
#endif
#if WITH_SWAY
            if (swayFlags[nodes[id].def])
                activeSway |= meshes;
#endif
#if WITH_STATIC_LAYER
            if (staticLayerFlags[nodes[id].def])
                activeStaticLayer |= meshes;
#endif
#if WITH_LIVE_MESHES
            if (liveMeshFlags[nodes[id].def]) {
                int mslot = ctzMask(meshes);
                V t = transformAt(id, true);
#if WITH_SWAY
                if (swayFlags[nodes[id].def])
                    rigidPose(mslot << 8, vec3(t.x, t.y, t.z), vec3());
                else
#endif
                    rigidPose(mslot << 8, t, vec3(t.rx, t.ry, t.rz));
                liveHandled |= meshes;
            }
#endif
            mask |= meshes;
#if WITH_LAMPS
            if (slot >= 0) {
#if WITH_OMNI_RANGE
                bool spot = def(id).kind == K_SpotLight3D && (bodyLamps & (1u << slot));
                if (def(id).kind == K_OmniLight3D || spot) {
                    V point = nodes[id].v[P_position];
                    if (bodyLamps & (1u << slot)) {
                        int parent = nodes[id].parent, body = bodyFor[parent];
                        if (body < 0 || states[body].id != parent) continue;
                        // Reserved bodies of the same template are contiguous.
                        while (body && bodies[body-1].def == bodies[body].def) {
                            --body;
                            ++slot;
                        }
                        auto &fields = nodes[parent].v;
                        point = binary(Add, fields[P_position], rotate(point, fields[P_rotation]));
                        if (spot && nodes[id].v[P_light_energy].real() > 0) {
                            V dir = rotate(rotate(vec3(0,0,-1), nodes[id].v[P_rotation]), fields[P_rotation]);
                            rasterSpot(slot, -point.z, -point.x, point.y, -dir.z, -dir.x, dir.y);
                        }
                    }
                    if (!spot) {
                        float range = nodes[id].v[P_omni_range].real();
                        if (range <= 0) continue;
                        rasterOmni(slot, -point.z, -point.x, point.y, range);
                    }
                }
#endif
#if WITH_LIVE_SUN
                if (def(id).kind == K_DirectionalLight3D) {
                    V axis = rotate(vec3(0,0,-1), nodes[id].v[P_rotation]);
                    rasterSun(slot,-axis.z,-axis.x,axis.y,nodes[id].v[P_light_color].i);
                }
#endif
                power[slot] = nodes[id].v[P_light_energy].real();
                if (truth(nodes[id].v[P_shadow_enabled]))
                    shadows |= 1u << slot;
            }
#endif
        }
    }
#if WITH_LAMPS
    rasterLights(power, shadows);
#endif
#ifdef APP_COPY_MASK
    rasterCopyCount(copies);
#endif
#if WITH_OCEAN
    rasterOcean(hasOcean, oceanTime, oceanStorm);
#endif
#if WITH_SWAY
    rasterSway(uint64_t(activeSway));
#endif
#if WITH_STATIC_LAYER
    rasterStaticLayer(uint64_t(activeStaticLayer));
#endif
#if WITH_ATMOSPHERE
    updateAtmosphere();
#endif
#ifdef APP_WIDE_MESHES
    rasterVisibleMask64(mask);
#else
    setPose(69, mask);
#endif
    for (int i = 0; i < BODY_COUNT; i++)
        if (states[i].id && bodies[i].meshes) {
            auto &n = nodes[states[i].id];
            V r = n.v[P_rotation];
            MeshMask bm = bodies[i].meshes;
#if WITH_LIVE_MESHES
            bm &= ~liveHandled;
#endif
            for (; bm; bm &= bm - 1) {
                int j = ctzMask(bm);
                int k = j << 8;
                V p = n.v[P_position];
#if WITH_MESH_SCALE
                auto &pose = poses[j];
                if (pose.scale) {
                    // The baked mesh includes its local translation. Keep
                    // the pivot fixed while scaling only its geometry.
                    V shift = rotate(pose.pivot, r);
                    float correction = 1.f - pose.scale * .001f;
                    p.x += shift.x * correction;
                    p.y += shift.y * correction;
                    p.z += shift.z * correction;
                    setPose(k + 44, pose.scale);
                }
#endif
                rigidPose(k, p, r);
            }
        }
#if WITH_VEHICLES
    for (int i = 0; i < WHEEL_COUNT; ++i) {
        if (!wheels[i].live())
            continue;
        V t = transformAt(wheels[i].id, true);
        auto placeWheel = [&]() {
            for (unsigned mask = wheelDefs[i].meshes; mask; mask &= mask-1)
                rigidPose(__builtin_ctz(mask) << 8, t, vec3(t.rx, t.ry, t.rz));
        };
        placeWheel();
#ifdef C3D_WHEEL_FIT
        // Shift only the rendered meshes along the suspension axis. The
        // native node, suspension impulse, body pose and telemetry stay intact.
        const auto &wheel = wheels[i];
        if (!wheelDefs[i].meshes || !world((wheel.slot<<8)+152,wheel.index)) continue;
        V axis = rotate(wheelDefs[i].direction,nodes[states[wheel.slot].id].v[P_rotation]);
        const float point[] = {wheel.read(157),wheel.read(158),wheel.read(159)};
        const float normal[] = {wheel.read(160),wheel.read(161),wheel.read(162)};
        float incidence = -(axis.x*normal[0]+axis.y*normal[1]+axis.z*normal[2]);
        if (incidence < .5f) continue;
        float penetration = 0;
        for (unsigned mask = wheelDefs[i].meshes; mask; mask &= mask-1) {
            float gap = rasterMeshClearance(__builtin_ctz(mask),point,normal,nullptr);
            if (-gap > penetration) penetration = -gap;
        }
        const float direction[] = {axis.x,axis.y,axis.z};
        float shift = rasterTreadLift(wheelDefs[i].meshes,point,normal,direction,
                                      penetration/incidence,wheel.config[0]);
        float travel = wheel.read(155) - wheel.config[1] + wheel.config[3];
        if (shift > travel) shift = travel;
        if (shift > wheel.config[0]) shift = wheel.config[0];
        if (shift <= 0) continue;
        t.x -= axis.x*shift;
        t.y -= axis.y*shift;
        t.z -= axis.z*shift;
        placeWheel();
#endif
    }
#endif
#if WITH_RIG
    updateRigs(lo(200, screen->deltaMs) * .001f);
#endif
#if APP_PROFILE
    uint32_t ticks[6]{};
    uint32_t result = rasterDraw(screen, rect, ticks);
    stats.submitted += ticks[3];
    stats.visible += ticks[4];
    stats.dropped += ticks[5];
    if (ticks[3] > stats.peakSubmitted) stats.peakSubmitted = ticks[3];
    if (ticks[4] > stats.peakVisible) stats.peakVisible = ticks[4];
    stats.dual += (result & 2u) != 0;
    stats.expanded += (result & 128u) != 0;
    for (int i = 0; i < 3; ++i)
        stats.kcycles[i] += ticks[i] / 1000u;
#else
    uint32_t result = rasterDraw(screen, rect, nullptr);
#endif
    if (!result)
        fail(75);
}
float dot3(V a, V b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
#if WITH_CHARACTER
#include "character.h"
#endif
#if WITH_RAY_QUERIES
#include "ray_query.h"
#endif
V spatialCall(V base, int method, const Args &args) {
    V a = args.a[0], b = args.a[1], c = args.a[2];
#if WITH_ASTAR
    if (base.t == ASTAR_3D)
        return astarCall(base, method, args);
#endif
#if WITH_SHADER_PARAMS
    if (base.t == SHADER_MAT && method == M_set_shader_parameter) {
#if WITH_OCEAN
        if (base.i > 0 && base.i <= high && oceanFlags[nodes[base.i].def]) {
            const char *name = str(a);
            if (same(name, "tempo")) oceanTime = b.real();
            else if (same(name, "temporal")) oceanStorm = b.real();
        }
#endif
        return {};
    }
#endif
#if WITH_INTEGRATE
    if (base.t == BODY_STATE) {
        int i=directSlot;
        if (!integrating || base.i!=integrating) {fail(76); return {};}
        auto &v = nodes[states[i].id].v;
        switch(method) {
        case M_get_step: return number(1.f/TICKS);
        case M_get_linear_velocity: return v[P_linear_velocity];
        case M_set_linear_velocity: v[P_linear_velocity]=a; return {};
        case M_set_angular_velocity: v[P_angular_velocity]=a; return {};
        case M_get_contact_count:
            return integer(lo(bodies[i].maxContacts,world((i<<8)+142,-1)));
        case M_get_contact_collider_object:
        case M_get_contact_local_normal: {
            int index=a.num();
            if (index<0 || index>=bodies[i].maxContacts) {fail(76); return {};}
            int other=world((i<<8)+142,index)-1;
            if (other<0 || other>=BODY_COUNT) {fail(76);return {};}
            if (method==M_get_contact_collider_object) return node(states[other].id);
            return vec3(world(143,6)/65536.f,world(143,7)/65536.f,world(143,8)/65536.f);
        }
        default: fail(76);return {};
        }
    }
#endif
    switch (method) {
#ifdef APP_SPRING_ARMS
    case M_get_hit_length: return number(armLengths[idOf(base)]);
    case M_get_length: return read(base, P_spring_length);
    case M_set_length: write(base, P_spring_length, a); break;
    case M_get_margin: return read(base, P_margin);
    case M_set_margin: write(base, P_margin, a); break;
    case M_get_collision_mask: return read(base, P_collision_mask);
    case M_set_collision_mask: write(base, P_collision_mask, a); break;
    case M_add_excluded_object:
    case M_remove_excluded_object:
    case M_clear_excluded_objects:
        return armException(idOf(base), method, a);
#endif
#if WITH_VEHICLES
    case M_get_rpm:
    case M_is_in_contact:
    case M_get_contact_body:
    case M_get_contact_normal:
    case M_get_contact_point:
    case M_get_skidinfo:
        return wheelCall(idOf(base), method);
#endif
#if WITH_INTEGRATE || WITH_CHARACTER
    case M_get_gravity: {
        int id=idOf(base), i=bodyFor[id];
        if (!id || i<0) {fail(79);return {};}
        return bodies[i].gravity;
    }
#endif
#if WITH_CHARACTER
    case M_move_and_slide:
    case M_is_on_floor:
    case M_is_on_wall:
    case M_is_on_ceiling:
    case M_get_floor_normal:
    case M_get_platform_velocity:
    case M_get_slide_collision_count: {
        int id = idOf(base), i = bodyFor[id];
        if (i < 0 || !id || def(id).kind != K_CharacterBody3D) {
            fail(79);
            return {};
        }
        auto &s = slides[i];
        if (method == M_move_and_slide)
            return boolean(moveCharacter(i));
        if (method == M_is_on_floor)
            return boolean(truth(s.floor));
        if (method == M_is_on_wall)
            return boolean(truth(s.wall));
        if (method == M_is_on_ceiling)
            return boolean(truth(s.ceiling));
        if (method == M_get_platform_velocity)
            return s.platformVelocity;
        if (method == M_get_floor_normal)
            return truth(s.floor) ? s.floor : vec3();
        return integer(s.count);
    }
#endif
#if WITH_TRANSFORM_CALLS
    case M_looking_at: {
        V up=args.count>=2 ? b : vec3(0,1,0);
        V z=vec3(base.x-a.x,base.y-a.y,base.z-a.z);
        if (truth(c)) z=scaledPoint(z,-1);
        auto cross=[](V u,V v){return vec3(u.y*v.z-u.z*v.y,u.z*v.x-u.x*v.z,u.x*v.y-u.y*v.x);};
        V x=cross(up,z);
        float zz=dot3(z,z),xx=dot3(x,x);
        if (base.t!=TRANSFORM || zz<1.e-12f || xx<1.e-12f) { fail(82); return {}; }
        z=scaledPoint(z,1/sqrtf(zz));
        x=scaledPoint(x,1/sqrtf(xx));
        return makeTransform(fromColumns(x,cross(z,x),z),base);
    }
#endif
#if WITH_BASIS
    case M_get_euler:
        return vec3(base.x, base.y, base.z);
    case M_rotated:
        if (base.t == VEC3) {
            float angle = b.real(), cs = cosf(angle), sn = sinf(angle), d = dot3(a, base);
            float cx = a.y * base.z - a.z * base.y;
            float cy = a.z * base.x - a.x * base.z;
            float cz = a.x * base.y - a.y * base.x;
            float k = d * (1.f - cs);
            return vec3(base.x * cs + cx * sn + a.x * k,
                        base.y * cs + cy * sn + a.y * k,
                        base.z * cs + cz * sn + a.z * k);
        }
        return composeBasis(axisBasis(a, b.real()), base);
#else
    case M_rotated:
        if (base.t == VEC3) {
            float angle = b.real(), cs = cosf(angle), sn = sinf(angle), d = dot3(a, base);
            float cx = a.y * base.z - a.z * base.y;
            float cy = a.z * base.x - a.x * base.z;
            float cz = a.x * base.y - a.y * base.x;
            float k = d * (1.f - cs);
            return vec3(base.x * cs + cx * sn + a.x * k,
                        base.y * cs + cy * sn + a.y * k,
                        base.z * cs + cz * sn + a.z * k);
        }
        fail(82);
        return {};
#endif
#if WITH_ACTOR_MATH
    case M_cross:
        return vec3(base.y*a.z - base.z*a.y, base.z*a.x - base.x*a.z, base.x*a.y - base.y*a.x);
    case M_absf: return number(__builtin_fabsf(a.real()));
    case M_signf: return number((a.real() > 0) - (a.real() < 0));
    case M_atan2: return number(atan2f(a.real(), b.real()));
    case M_cos: return number(cosf(a.real()));
    case M_sin: return number(sinf(a.real()));
    case M_acos: return number(1.57079632679f - asinf(a.real() < -1 ? -1 : a.real() > 1 ? 1 : a.real()));
    case M_set_linear_velocity:
        write(base, P_linear_velocity, a);
        break;
    case M_add_collision_exception_with:
    case M_remove_collision_exception_with: {
        int i = bodyFor[idOf(base)], j = bodyFor[idOf(a)];
        if (i < 0 || j < 0 || i == j) { fail(76); return {}; }
        send((i << 8) + 134, (method == M_add_collision_exception_with ? 1 : -1) * (j + 1));
        break;
    }
#if WITH_BASIS
    case M_scaled:
        if (base.t != BASIS || a.t != VEC3 || a.x != a.y || a.x != a.z || a.x <= 0)
            fail(82);
        return withScale(base, basisScale(base) * a.x);
    case M_orthonormalized:
        if (base.t != BASIS && base.t != TRANSFORM) fail(82);
        base.i = 0;
        return base;
#endif
#endif
    case M_get_axis:
        return number(strength(str(b)) - strength(str(a)));
#if WITH_TRANSFORM_CALLS
    case M_get_transform:
    case M_get_camera_transform:
    case M_get_global_transform:
        return transformAt(idOf(base), method != M_get_transform);
    case M_is_set_as_top_level:
        return boolean(truth(read(base, P_top_level)));
    case M_set_global_position:
    case M_set_global_transform:
        write(base, method == M_set_global_position ? P_global_position : P_global_transform, a);
        break;
    case M_set_transform:
    case M_set_as_top_level:
        write(base, method == M_set_transform ? P_transform : P_top_level, a);
        break;
#endif
#if WITH_RAY_QUERIES
    case M_get_instance_id:
        return integer(nodes[idOf(base)].gen);
    case M_get_world_3d:
        return nodes[idOf(base)].inside ? V{WORLD_3D, 1} : V{};
    case M_get_space:
    case M_get_direct_space_state:
        return spaceOf(base, method == M_get_direct_space_state);
    case M_space_get_direct_state:
        return a.t == SPACE_RID ? V{DIRECT_SPACE, 1} : V{};
    case M_intersect_ray:
        return intersectRay(base, a);
    case M_get_rid:
        return bodyRid(idOf(base));
#elif WITH_RAY_HITS
    case M_get_rid: {
        int id = idOf(base);
        return {BODY_RID, id, float(nodes[id].gen)};
    }
#else
    case M_get_rid:
        return integer(idOf(base));
#endif
    case M_reset_physics_interpolation:
        break; // This profile renders the last fixed pose directly.
    case M_deg_to_rad:
        return number(a.real() * .01745329252f);
    case M_length_squared:
        return number(dot3(base, base));
    case M_is_stopped:
        return boolean(nodes[idOf(base)].v[P_time_left].real() <= 0);
    case M_get_license_text:
        return text(engineLicense);
#if WITH_FORCE_RAY
    case M_force_raycast_update: {
        int id = idOf(base);
        if (!id || def(id).kind != K_RayCast3D || !worldActive || !nodes[id].inside)
            fail(92);
        else
            raycast(id, true);
        return {};
    }
#endif
#if WITH_RAY_HITS
    case M_get_collider:
    case M_get_collider_rid:
    case M_get_collider_shape:
    case M_get_collision_face_index:
    case M_get_collision_point:
    case M_get_collision_normal: {
        int id = idOf(base);
        if (!id || def(id).kind != K_RayCast3D || args.count) {
            fail(92);
            return {};
        }
        auto &r = raySnapshot(id);
        if (method == M_get_collision_point) return r.point;
        if (method == M_get_collision_normal) return r.normal;
        if (method == M_get_collision_face_index) return integer(r.face);
        if (method == M_get_collider_shape) return integer(r.shape);
        V other{OBJECT, r.collider, float(r.generation)};
        if (method == M_get_collider_rid) return {BODY_RID, r.collider, other.x};
        return validNode(other) ? other : V{};
    }
#endif
    case M_is_colliding:
        return boolean(hits[idOf(base)]);
    case M_get_contact_count:
    case M_apply_central_force:
    case M_apply_central_impulse: {
        int i = bodyFor[idOf(base)];
        if (i < 0) {
            fail(76);
            return {};
        }
        if (method == M_get_contact_count)
            return integer(states[i].contacts);
        syncBody(i);
        vector(0, a);
        send((i << 8) + (method == M_apply_central_force ? 8 : 7));
        // The scene reads the last server snapshot until the next physics sync.
        break;
    }
    case M_look_at_from_position:
        nodes[idOf(base)].v[P_position] = a;
        a = b;
        [[fallthrough]];
    case M_look_at: {
        requestBodySync(idOf(base));
        auto &n = nodes[idOf(base)];
        V d = binary(Sub, a, n.v[P_position]);
        n.v[P_rotation] = vec3(atan2f(d.y, sqrtf(d.x * d.x + d.z * d.z)), atan2f(-d.x, -d.z), 0);
        break;
    }
    case M_dot:
        return number(dot3(base, a));
    case M_length:
        return number(sqrtf(dot3(base, base)));
    case M_distance_to: {
        V d = binary(Sub, base, a);
        return number(sqrtf(dot3(d, d)));
    }
    case M_distance_squared_to: {
        V d = binary(Sub, base, a);
        return number(dot3(d, d));
    }
    case M_direction_to: {
        V d = binary(Sub, a, base);
        float len = sqrtf(dot3(d, d));
        return len > 0.f ? vec3(d.x / len, d.y / len, d.z / len) : vec3();
    }
    case M_get_parent_node_3d: {
        int id = idOf(base), p = id ? nodes[id].parent : 0;
        return p && def(p).kind >= K_Node3D ? node(p) : V{};
    }
    case M_rotate_x:
    case M_rotate_y:
    case M_rotate_z: {
        int id = idOf(base);
        if (id) {
            V r = nodes[id].v[P_rotation];
            if (r.t != VEC3) r = vec3();
            if (method == M_rotate_x) r.x += a.real();
            else if (method == M_rotate_y) r.y += a.real();
            else r.z += a.real();
            write(base, P_rotation, r);
        }
        break;
    }
    case M_atan:
        return number(atan2f(a.real(), 1.f));
    case M_ceili: {
        int i = int(a.real());
        return integer(i + (a.real() > float(i)));
    }
    case M_maxf:
        return number(a.real() > b.real() ? a.real() : b.real());
    case M_minf:
        return number(a.real() < b.real() ? a.real() : b.real());
    case M_move_toward: {
        if (base.t == VEC3) {
            V d = vec3(a.x - base.x, a.y - base.y, a.z - base.z);
            float dist = sqrtf(dot3(d, d)), step = b.real();
            if (dist <= step || dist < 1e-12f) return a;
            float s = step / dist;
            return vec3(base.x + d.x * s, base.y + d.y * s, base.z + d.z * s);
        }
        if (base.vector()) {
            float dx = a.x - base.x, dy = a.y - base.y;
            float dist = sqrtf(dx * dx + dy * dy), step = b.real();
            if (dist <= step || dist < 1e-12f) return a;
            float s = step / dist;
            return vec(base.x + dx * s, base.y + dy * s);
        }
        float distance = b.real() - a.real();
        if (__builtin_fabsf(distance) <= c.real())
            return b;
        return number(a.real() + (distance < 0 ? -c.real() : c.real()));
    }
    case M_lerpf:
    case M_lerp:
        if (base.t == VEC3)
            return mix3(base, a, b.real());
        return binary(Add, a, binary(Mul, binary(Sub, b, a), c));
    case M_abs:
        return number(__builtin_fabsf(a.real()));
    case M_clampf:
        return number(a.real() < b.real() ? b.real() : a.real() > c.real() ? c.real() : a.real());
    case M_has:
        return binary(In, a, base);
    case M_resize: {
        int n = a.num();
        if (n < 0 || n > MAX_VALUES) {
            fail(9);
            break;
        }
        auto &l = list(base);
        while (!error && l.count < n)
            append(base, {});
        l.count = lo(n, l.count);
        return integer(0);
    }
    case M_pick_random:
        return length(base) ? at(base, pick(length(base))) : V{};
    case M_linear_to_db: {
        float x = a.real();
        if (x <= 0)
            return number(-__builtin_inff());
        int e = 0;
        while (x >= 2 && e < 128) {
            x *= .5f;
            e++;
        }
        while (x < 1 && e > -150) {
            x *= 2;
            e--;
        }
        float y = (x - 1) / (x + 1), z = y * y;
        return number(6.02059991f * e + 17.3717793f * y * (1 + z * (1.f / 3 + z * (.2f + z / 7))));
    }
    case M_print_debug:
    case M_push_warning:
    case M_push_error:
        screen->log(str(a));
        break;
    default:
        fail(32);
    }
    return {};
}
