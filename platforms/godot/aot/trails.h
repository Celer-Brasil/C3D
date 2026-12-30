// Point emitters attached to a physics body. Every reserved instance owns
// a fixed ring of world positions, even when its node id is later reused.
struct TrailPoint {
    float x, y, z, age;
};
struct TrailState {
    int id, gen, next, live;
    float until;
    Triple last;
};
static TrailPoint trailPoints[TRAIL_POINTS];
static TrailState trailState[TRAIL_COUNT];
static bool trailDirty;

static void advanceTrails() {
    constexpr float dt = 1.f / TICKS;
    for (int e = 0; e < TRAIL_COUNT; ++e) {
        const auto &t = trails[e];
        auto &state = trailState[e];
        int body = states[t.body].id;
        int id = body ? nodes[body].first : 0;
        while (id && nodes[id].def != t.def) id = nodes[id].next;
        if (state.live) trailDirty = true;
        if (!id || !nodes[id].inside || nodes[id].gen != state.gen) {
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
                if (++state.next == spec.count) state.next = 0;
                if (state.live < spec.count) ++state.live;
            }
            state.until -= dt;
        } else state.until = 0;
        state.last = {p.x, p.y, p.z};
        if (state.live) trailDirty = true;
    }
}

static void drawTrails() {
    for (int e = 0; e < TRAIL_COUNT; ++e) {
        auto &state = trailState[e];
        if (!state.live || nodes[state.id].gen != state.gen || !nodes[state.id].inside) continue;
        int parent = state.id;
        while (parent && truth(nodes[parent].v[P_visible])) parent = nodes[parent].parent;
        if (parent) continue;
        const auto &t = trails[e];
        const auto &s = bursts[t.preset];
        for (int j = state.live; j > 0; --j) {
            int k = state.next - j;
            const auto &p = trailPoints[t.first + (k < 0 ? k + s.count : k)];
            float g = .5f * p.age * p.age;
            drawParticle(s, p.age / s.duration, p.x + s.gravity[0] * g,
                         p.y + s.gravity[1] * g, p.z + s.gravity[2] * g);
        }
    }
}
