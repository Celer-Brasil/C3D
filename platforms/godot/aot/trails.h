// Point emitters attached to a physics body. Every reserved instance owns
// a fixed ring of world positions, even when its node id is later reused.
struct TrailPoint {
    float x, y, z, age;
#ifdef WITH_TRAIL_MOTION
    Triple velocity;
    float slowdown, cs, sn;
#endif
};
struct TrailState {
    int id, gen, next, live;
    float until;
    Triple last;
#ifdef WITH_TRAIL_MOTION
    unsigned seed;
#endif
};
static TrailPoint trailPoints[TRAIL_POINTS];
static TrailState trailState[TRAIL_COUNT];
static bool trailDirty;

#ifdef WITH_TRAIL_MOTION
static void launchTrail(TrailPoint &p, const Burst &s, const float *range, V rotation, unsigned &seed) {
    auto random = [&]() {
        seed = seed * 1664525u + 1013904223u;
        return (seed >> 8) * (1.f/16777216.f);
    };
    float y = random()*2 - 1, azimuth = random()*6.2831853f;
    float spread = sinf(s.spread), radial = sqrtf(1-y*y)*spread;
    V direction = vec3(s.axis[0]+radial*cosf(azimuth), s.axis[1]+y*spread, s.axis[2]+radial*sinf(azimuth));
    float speed = s.minimum + random()*(s.speed-s.minimum);
    float gain = speed / sqrtf(direction.x*direction.x + direction.y*direction.y + direction.z*direction.z + 1e-9f);
    auto v = rotate(direction, rotation);
    p.velocity = {v.x*gain, v.y*gain, v.z*gain};
    p.slowdown = speed > 0 ? (range[0]+random()*(range[1]-range[0])) / speed : 0;
    float angle = range[2] + random()*(range[3]-range[2]);
    p.cs = cosf(angle);
    p.sn = sinf(angle);
}
#endif

static void advanceTrails() {
    constexpr float dt = 1.f / TICKS;
    for (int e = 0; e < TRAIL_COUNT; ++e) {
        const auto &t = trails[e];
        auto &state = trailState[e];
        int body = states[t.body].id;
        int id = body ? nodes[body].first : 0;
        while (id && nodes[id].def != t.def) id = nodes[id].next;
        if (state.live) trailDirty = true;
        if (!id || id != state.id || !nodes[id].inside || nodes[id].gen != state.gen) {
            state = {};
            if (!id || !nodes[id].inside) continue;
        }
        const auto &spec = bursts[t.preset];
        auto *points = trailPoints + t.first;
        auto &fields = nodes[body].v;
        V p = fields[P_position];
        if (spec.origin[0] || spec.origin[1] || spec.origin[2]) {
            V offset = rotate(vec3(spec.origin[0], spec.origin[1], spec.origin[2]), fields[P_rotation]);
            p.x += offset.x; p.y += offset.y; p.z += offset.z;
        }
        if (!state.gen) {
            state.id = id;
#ifdef WITH_TRAIL_MOTION
            state.seed = unsigned(id) * 7919u + nodes[id].gen;
#endif
            state.gen = nodes[id].gen;
            state.last = {p.x, p.y, p.z};
        }
        while (state.live) {
            int oldest = state.next - state.live;
            if (oldest < 0) oldest += spec.count;
            if (points[oldest].age + dt < spec.duration) break;
            --state.live;
        }
        for (int j = 1; j <= state.live; ++j) {
            int at = state.next - j;
            points[at < 0 ? at + spec.count : at].age += dt;
        }
        if (truth(nodes[id].v[P_emitting])) {
            // Distribute births along this physics segment. Skip births that
            // would already have expired for lifetimes shorter than a step.
            float interval = spec.duration / spec.count;
            if (state.until < dt - spec.duration) {
                int skip = int((dt - spec.duration - state.until) / interval);
                state.until += skip * interval;
            }
            for (int i = 0; i <= spec.count && state.until < dt; ++i, state.until += interval) {
                if (dt - state.until >= spec.duration) continue;
                V pos = mix3(state.last, p, state.until * TICKS);
                points[state.next] = {pos.x, pos.y, pos.z, dt - state.until};
#ifdef WITH_TRAIL_MOTION
                launchTrail(points[state.next], spec, trailMotion[t.preset], fields[P_rotation], state.seed);
#endif
                if (++state.next == spec.count) state.next = 0;
                if (state.live < spec.count) ++state.live;
            }
            state.until -= dt;
        } else state.until = 0;
        state.last = {p.x, p.y, p.z};
        if (state.live) trailDirty = true;
    }
}

#if TRAIL_SCALE > 1
extern "C" void drawWorldTrails(uint16_t *target) {
#else
static void drawTrails() {
    uint16_t *target = nullptr;
#endif
    for (int e = 0; e < TRAIL_COUNT; ++e) {
        auto &state = trailState[e];
        if (!state.live || nodes[state.id].gen != state.gen || !nodes[state.id].inside) continue;
        int parent = state.id;
        while (parent && truth(nodes[parent].v[P_visible])) parent = nodes[parent].parent;
#if WITH_COMPOSITION
        if (parent && parent != viewportRoot) continue;
#else
        if (parent) continue;
#endif
        const auto &t = trails[e];
        const auto &s = bursts[t.preset];
        for (int j = state.live; j > 0; --j) {
            int k = state.next - j;
            const auto &p = trailPoints[t.first + (k < 0 ? k + s.count : k)];
            float g = .5f * p.age * p.age;
            float x = p.x + s.gravity[0]*g, y = p.y + s.gravity[1]*g, z = p.z + s.gravity[2]*g;
#ifdef WITH_TRAIL_MOTION
            // Linear damping removes speed until rest. Never reverse a particle.
            float t = p.slowdown*p.age > 1 ? 1/p.slowdown : p.age;
            t *= 1 - .5f * p.slowdown*t;
            drawParticle(s, p.age/s.duration, x+p.velocity.x*t, y+p.velocity.y*t,
                         z+p.velocity.z*t, target, TRAIL_SCALE, p.cs, p.sn);
#else
            drawParticle(s, p.age/s.duration, x, y, z, target, TRAIL_SCALE);
#endif
        }
    }
}
