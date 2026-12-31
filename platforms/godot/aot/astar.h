// Minimal freestanding AStar3D graph pool for APP1 3D scenes.
struct AStarGraph {
    static constexpr int MAX_POINTS = 64, MAX_EDGES = 8;
    bool active;
    int count;
    struct Point {
        int id;
        float x, y, z, weight;
        int edges[MAX_EDGES];
        uint8_t edgeCount;
        bool used, disabled;
    } pts[MAX_POINTS];

    int findIndex(int id) const {
        for (int i = 0; i < count; ++i)
            if (pts[i].used && pts[i].id == id) return i;
        return -1;
    }
    void addPoint(int id, float x, float y, float z, float w = 1.f) {
        int idx = findIndex(id);
        if (idx < 0) {
            for (int i = 0; i < count; ++i)
                if (!pts[i].used) { idx = i; break; }
            if (idx < 0) {
                if (count >= MAX_POINTS) { fail(108); return; }
                idx = count++;
            }
            pts[idx] = {};
            pts[idx].used = true;
            pts[idx].id = id;
        }
        pts[idx].x = x; pts[idx].y = y; pts[idx].z = z;
        pts[idx].weight = w > 0 ? w : 1.f;
    }
    void linkOne(int a, int b) {
        auto &p = pts[a];
        for (int i = 0; i < p.edgeCount; ++i)
            if (p.edges[i] == b) return;
        if (p.edgeCount < MAX_EDGES) p.edges[p.edgeCount++] = b;
    }
    void connect(int idA, int idB, bool bidi = true) {
        int a = findIndex(idA), b = findIndex(idB);
        if (a < 0 || b < 0 || a == b) return;
        linkOne(a, b);
        if (bidi) linkOne(b, a);
    }
    int closest(float x, float y, float z, bool includeDisabled = false) const {
        int best = -1;
        float bestD2 = 1e30f;
        for (int i = 0; i < count; ++i) {
            const auto &p = pts[i];
            if (!p.used || (!includeDisabled && p.disabled)) continue;
            float dx = p.x - x, dy = p.y - y, dz = p.z - z;
            float d2 = dx * dx + dy * dy + dz * dz;
            if (best < 0 || d2 < bestD2) {
                best = p.id;
                bestD2 = d2;
            }
        }
        return best;
    }
    V path(int fromId, int toId) const {
        V out = array();
        int s = findIndex(fromId), g = findIndex(toId);
        if (s < 0 || g < 0 || pts[s].disabled || pts[g].disabled) return out;
        if (s == g) {
            append(out, vec3(pts[s].x, pts[s].y, pts[s].z));
            return out;
        }
        float gScore[MAX_POINTS], fScore[MAX_POINTS];
        int cameFrom[MAX_POINTS];
        uint8_t state[MAX_POINTS]{}; // 0=unseen, 1=open, 2=closed
        for (int i = 0; i < count; ++i) {
            gScore[i] = 1e30f;
            fScore[i] = 1e30f;
            cameFrom[i] = -1;
        }
        auto dist = [&](int a, int b) {
            float dx = pts[a].x - pts[b].x, dy = pts[a].y - pts[b].y, dz = pts[a].z - pts[b].z;
            return sqrtf(dx * dx + dy * dy + dz * dz);
        };
        gScore[s] = 0.f;
        fScore[s] = dist(s, g);
        state[s] = 1;
        while (true) {
            int cur = -1;
            float best = 1e30f;
            for (int i = 0; i < count; ++i)
                if (state[i] == 1 && fScore[i] < best) { best = fScore[i]; cur = i; }
            if (cur < 0) return out;
            if (cur == g) break;
            state[cur] = 2;
            for (int k = 0; k < pts[cur].edgeCount; ++k) {
                int nb = pts[cur].edges[k];
                if (state[nb] == 2 || !pts[nb].used || pts[nb].disabled) continue;
                float cand = gScore[cur] + dist(cur, nb) * pts[nb].weight;
                if (cand < gScore[nb]) {
                    cameFrom[nb] = cur;
                    gScore[nb] = cand;
                    fScore[nb] = cand + dist(nb, g);
                    state[nb] = 1;
                }
            }
        }
        int chain[MAX_POINTS], n = 0;
        for (int cur = g; cur >= 0 && n < MAX_POINTS; cur = cameFrom[cur])
            chain[n++] = cur;
        for (int i = n - 1; i >= 0; --i) {
            const auto &p = pts[chain[i]];
            append(out, vec3(p.x, p.y, p.z));
        }
        return out;
    }
};
constexpr int MAX_ASTAR = 16;
AStarGraph astarGraphs[MAX_ASTAR];
void resetAStar() {
    for (auto &g : astarGraphs) g = {};
}
V createAStar() {
    for (int i = 0; i < MAX_ASTAR; ++i) {
        if (!astarGraphs[i].active) {
            astarGraphs[i] = {};
            astarGraphs[i].active = true;
            return {ASTAR_3D, i + 1};
        }
    }
    fail(108);
    return {};
}
V astarCall(const V &base, int method, const Args &args) {
    if (base.t != ASTAR_3D || base.i <= 0 || base.i > MAX_ASTAR || !astarGraphs[base.i - 1].active) {
        fail(108);
        return {};
    }
    auto &g = astarGraphs[base.i - 1];
    V a = args.a[0], b = args.a[1], c = args.a[2];
    switch (method) {
    case M_add_point:
        g.addPoint(a.num(), b.x, b.y, b.z, args.count >= 3 ? c.real() : 1.f);
        return {};
    case M_connect_points:
        g.connect(a.num(), b.num(), args.count < 3 || truth(c));
        return {};
    case M_get_closest_point:
        return integer(g.closest(a.x, a.y, a.z, args.count >= 2 && truth(b)));
    case M_get_point_path:
        return g.path(a.num(), b.num());
    case M_clear:
        g.count = 0;
        return {};
    default:
        fail(108);
        return {};
    }
}
