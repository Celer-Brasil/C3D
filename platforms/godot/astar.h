#pragma once

// Perfil AStar3D sem pesos. Os IDs compactos indexam os bits das adjacencias.
// Caminhos sao valores independentes, inclusive se o grafo for alterado depois.
struct GDPath {
    GDVector points[32];
    int count;
    int64_t size() const { return count; }
    bool is_empty() const { return count == 0; }
    GDVector at(int64_t i) const {
        if (i < 0) i += count;
        return i >= 0 && i < count ? points[i] : GDVector{};
    }
};

struct GDAStar {
    GDVector points[32];
    uint32_t edges[32], present;
    bool has_point(int64_t id) const {
        return id >= 0 && id < 32 && (present & (1u << id));
    }
    void add_point(int64_t id, GDVector p) {
        if (id < 0 || id >= 32) return;
        points[id] = p;
        present |= 1u << id;
    }
    void connect_points(int64_t a, int64_t b, bool both = true) {
        if (!has_point(a) || !has_point(b)) return;
        edges[a] |= 1u << b;
        if (both) edges[b] |= 1u << a;
    }
    int64_t get_closest_point(GDVector p) const {
        int best = -1;
        float distance = 0;
        for (int i = 0; i < 32; ++i) if (has_point(i)) {
            const float d = p.distance_squared_to(points[i]);
            if (best < 0 || d < distance) { best = i; distance = d; }
        }
        return best;
    }
    GDPath get_point_path(int64_t from, int64_t to) const {
        GDPath path{};
        if (!has_point(from) || !has_point(to)) return path;
        uint32_t open = 1u << from, closed = 0;
        float cost[32]{}, total[32]{};
        int parent[32]{};
        while (open) {
            int u = -1;
            for (int i = 0; i < 32; ++i) {
                if (!(open & (1u << i))) continue;
                if (u < 0 || total[i] < total[u] || (total[i] == total[u] && cost[i] > cost[u])) u = i;
            }
            if (u == to) {
                for (int i = u; ; i = parent[i]) {
                    ++path.count;
                    if (i == from) break;
                }
                for (int i = path.count; i > 0; --i) {
                    path.points[i-1] = points[u];
                    u = parent[u];
                }
                break;
            }
            open &= ~(1u << u);
            closed |= 1u << u;
            const uint32_t candidates = edges[u] & ~closed;
            for (int v = 0; v < 32; ++v) {
                if (!(candidates & (1u << v))) continue;
                const float d = cost[u] + points[u].distance_to(points[v]);
                if ((open & (1u << v)) && d >= cost[v]) continue;
                parent[v] = u;
                cost[v] = d;
                total[v] = d + points[v].distance_to(points[to]);
                open |= 1u << v;
            }
        }
        return path;
    }
};
