// ---- Geometria
static inline int32_t fixed(float v, float one) { return toInt(v * one); }

#ifdef C3D_MIPMAPS
static inline const Texture* nextMip(const Texture* image) {
    const unsigned bytes = unsigned(image->width)*image->height*2;
    const auto* pixels = reinterpret_cast<const uint8_t*>(image+1);
    return reinterpret_cast<const Texture*>(pixels + ((bytes+3) & ~3u));
}

// Derivadas de (u/z,v/z)/(1/z) no centro do triangulo ja recortado.
// Escolher uma vez aqui preserva o custo e o layout do rasterizador.
static const Texture* mipLevel(const Mapping& map, Vec center) {
    const Texture* image = map.image;
    const float depth = 1.0f/center.z;
    const float u = center.x*depth, v = center.y*depth;
    const float du = upper(size(map.dx.x-u*map.dx.z),size(map.dy.x-u*map.dy.z))*depth;
    const float dv = upper(size(map.dx.y-v*map.dx.z),size(map.dy.y-v*map.dy.z))*depth;
    for (unsigned left = (image->clamp & ~64u) >> 2; left && left <= 9; --left) {
        if (upper(du*image->width,dv*image->height) < 2.0f) break;
        image = nextMip(image);
    }
    return image;
}
#endif

#ifdef C3D_TRIM_STRIPS
// Use the same 16.16 edges and pixel-center rounding as draw(). Within a
// strip each edge is linear unless the short edge changes at y1. Keep
// strips across that change, and very steep edges that might wrap around
// the signed coordinate range and return to the same side of the viewport.
static bool outsideStrip(const Tri& t, int width, int first, int last) {
    if (first < t.y1 && last >= t.y1) return false;
    const int side = first < t.y1 ? 1 : 2;
    auto edge = [&](int k, int origin) {
        return uint32_t(t.edge[k]) + 65535u + uint32_t(t.slope[k]) * uint32_t(first - origin);
    };
    auto region = [&](int32_t a, int32_t b) {
        if (a < 65536 && b < 65536) return -1;
        return int(a >= width * 65536 && b >= width * 65536);
    };
    const uint32_t a = edge(0, t.y0), b = edge(side, side == 1 ? t.y0 : t.y1);
    const int where = region(int32_t(a), int32_t(b));
    if (!where) return false;
    constexpr int bound = 0x3fffffff / (kStrip - 1);
    if (t.slope[0] < -bound || t.slope[0] > bound ||
        t.slope[side] < -bound || t.slope[side] > bound) return false;
    const uint32_t n = last - first;
    return region(int32_t(a + n*t.slope[0]), int32_t(b + n*t.slope[side])) == where;
}
#endif

/** c = cor de cada vertice, de 0.4 a 247. Coordenadas dentro da faixa de guarda. */
#ifdef C3D_FAST_GEOMETRY
__attribute__((optimize("Os")))
#endif
static void addTri(const State& s, Batch& o, const Projected* const v[3], const float (*c)[3], uint32_t kind,
                   [[maybe_unused]] const TexCoords* tex = nullptr) {
    int k0 = 0, k1 = 1, k2 = 2;
    if (v[k1]->y < v[k0]->y) { const int t = k0; k0 = k1; k1 = t; }
    if (v[k2]->y < v[k1]->y) { const int t = k1; k1 = k2; k2 = t; }
    if (v[k1]->y < v[k0]->y) { const int t = k0; k0 = k1; k1 = t; }
    const Projected &a = *v[k0], &b = *v[k1], &d = *v[k2];
    const int y0 = ceilInt(a.y - 0.5f), y2 = ceilInt(d.y - 0.5f);
    int top = max(y0, 0);
#ifdef C3D_WATER_RANGE
    if (kind >= ShaderKind) top = max(top, s.waterTop[kind-ShaderKind]);
#endif
    int bottom = min(y2, s.h);
    if (top >= bottom) return;
    const int x0 = max(ceilInt(lower(a.x, lower(b.x, d.x)) - 0.5f), 0), x1 = min(ceilInt(upper(a.x, upper(b.x, d.x)) - 0.5f), s.w);
    if (x0 >= x1) return;
    const float ux = b.x - a.x, uy = b.y - a.y, vx = d.x - a.x, vy = d.y - a.y;
    const float area = ux * vy - uy * vx;
    if (size(area) < 1e-3f) return;
    if (o.count >= kTris / 2) { ++o.dropped; return; }
    Tri& t = o.tri[o.count];
    const int y1 = ceilInt(b.y - 0.5f);
    t.y0 = int16_t(y0); t.y1 = int16_t(y1); t.y2 = int16_t(y2);
    t.kind = kind;
    // Cada borda parte dos proprios extremos: vizinhos chegam ao mesmo x.
    const float first = float(y0) + 0.5f, second = float(y1) + 0.5f;
    const float s0 = vx / vy, s1 = uy > 0 ? ux / uy : 0, s2 = d.y > b.y ? (d.x - b.x) / (d.y - b.y) : 0;
    t.edge[0] = fixed(a.x + (first - a.y) * s0 - 0.5f, 65536.0f);
    t.edge[1] = fixed(a.x + (first - a.y) * s1 - 0.5f, 65536.0f);
    t.edge[2] = fixed(b.x + (second - b.y) * s2 - 0.5f, 65536.0f);
    t.slope[0] = fixed(s0, 65536.0f); t.slope[1] = fixed(s1, 65536.0f); t.slope[2] = fixed(s2, 65536.0f);
    int i0 = top / kStrip, i1 = (bottom - 1) / kStrip;
#ifdef C3D_TRIM_STRIPS
    // Shorten only the bin list. Keep the original plane and edge origins
    // so retained strips evaluate exactly the same depths, UVs and colors.
    if (i1 - i0 > 1 && (x0 == 0 || x1 == s.w)) {
        while (i0 < i1 && outsideStrip(t, s.w, top, (i0 + 1)*kStrip - 1)) {
            ++i0;
            top = i0*kStrip;
        }
        while (i0 < i1 && outsideStrip(t, s.w, i1*kStrip, bottom - 1)) {
            bottom = i1*kStrip;
            --i1;
        }
    }
#endif
#ifdef C3D_ALPHA_TEXTURES
    // The opaque fallback would fill all holes and occlude objects behind them.
    if (tex && (tex->image->clamp & 64) && o.mapped >= C3D_TEXTURE_TRIS/2) {
        ++o.dropped;
        return;
    }
#endif
    if (o.refs + uint32_t(i1 - i0 + 1) > kRefs / 2) { ++o.dropped; return; }
    o.refs += uint32_t(i1 - i0 + 1);
    o.rows[o.count++] = uint32_t(top << 16 | bottom);
    const int ref = floorInt(a.x);
    t.x = int16_t(ref);
    const float inv = 1.0f / area, ox = float(ref) + 0.5f - a.x, oy = first - a.y;
#ifdef C3D_TEXTURE_TRIS
    float plain[3][3];
    if (tex && o.mapped < C3D_TEXTURE_TRIS/2) {
        // Usar a profundidade real, sem saturacao nem vies do z-buffer.
        const auto attr = [&](int i) {
            return Vec{tex->uv[i][0], tex->uv[i][1], 1} * (1.0f/v[i]->deep);
        };
        const Vec origin = attr(k0), p = attr(k1) - origin, q = attr(k2) - origin;
        t.kind = Mapped + o.mapped;
        Mapping& map = o.mapping[o.mapped++];
        map.image = tex->image;
#ifdef C3D_CLEARCOAT
        // Same affine plane as the diffuse lighting. Apply *after*
        // sampling the base texture so dark albedo can reflect light.
        const float base = tex->uv[k0][2];
        const float left = tex->uv[k1][2] - base, right = tex->uv[k2][2] - base;
        const float hx = (left*vy - right*uy)*inv, hy = (right*ux - left*vx)*inv;
        map.coat = {base + ox*hx + oy*hy, hx, hy};
#endif
        map.dx = (p*vy - q*uy)*inv;
        map.dy = (q*ux - p*vx)*inv;
        map.at = origin + map.dx*ox + map.dy*oy;
#ifdef C3D_MIPMAPS
        if (s.mipmaps && (map.image->clamp & 60)) {
            map.image = mipLevel(map,origin + (p+q)*(1.0f/3));
            if (map.image != tex->image) ++o.minified;
        }
#endif
    } else if (tex) {
        // Sem espaco para UV, preservar a face e devolver a nevoa ao vertice.
        ++o.fallback;
#ifdef C3D_GRID_FIRST
        // Distant GridMap triangles can exhaust the perspective mapping
        // pool. Keep their material using one sample of the coarsest mip.
        const Texture* image = tex->image;
        for (unsigned n = (image->clamp & ~64u) >> 2; n && n <= 9; --n) image = nextMip(image);
        const auto* data = reinterpret_cast<const uint16_t*>(image+1);
        const unsigned rgb = data[(image->height / 2)*image->width + image->width / 2];
        for (int i = 0; i < 3; ++i) {
            plain[i][0] = c[i][0] * float(rgb >> 11) * (1.0f/31);
            plain[i][1] = c[i][1] * float((rgb >> 5) & 63) * (1.0f/63);
            plain[i][2] = c[i][2] * float(rgb & 31) * (1.0f/31);
        }
        c = plain;
#endif
        if (s.fogFar > 0) {
            for (int i = 0; i < 3; ++i) {
                const float fog = min(1.0f,v[i]->deep/s.fogFar);
                for (int k = 0; k < 3; ++k)
                    plain[i][k] = min(247.0f,c[i][k] + (float(s.haze[k])-c[i][k])*fog);
            }
            c = plain;
        }
    }
#endif
    const float value[4][3] = {{a.z, b.z, d.z}, {c[k0][0], c[k1][0], c[k2][0]}, {c[k0][1], c[k1][1], c[k2][1]}, {c[k0][2], c[k1][2], c[k2][2]}};
#ifdef C3D_FLAT_MATERIALS
    for (int i = 1; i < 4; ++i) t.at[i] = fixed(c[0][i-1],65536.0f);
    constexpr int fields = 1;
#else
#ifdef C3D_SWAY
    if (kind == Uniform) {
        for (int i = 1; i < 4; ++i) t.at[i] = fixed(c[0][i-1],65536.0f);
        // Cor constante. Guardar o RGB565 no lugar do gradiente vermelho.
        t.dx[1] = pack565((t.at[1]+262144)>>16,(t.at[2]+131072)>>16,(t.at[3]+262144)>>16);
    }
    const int fields = kind == Shade || kind == Uniform ? 1 : 4;
#else
    const int fields = kind == Shade ? 1 : 4;
#endif
#endif
    for (int i = 0; i < fields; ++i) {
        const float p = value[i][1] - value[i][0], q = value[i][2] - value[i][0], one = i ? 65536.0f : 16384.0f;
        float gx = (p * vy - q * uy) * inv, gy = (q * ux - p * vx) * inv, at = value[i][0] + ox * gx + oy * gy;
        // Lasca de perfil: o gradiente explode em menos de um pixel.
        const float most = i ? 500.0f : 8000.0f;
        if (upper(size(gx), size(gy)) > most) { gx = gy = 0; at = (value[i][0] + value[i][1] + value[i][2]) * (1.0f/3.0f); }
        t.at[i] = fixed(at, one); t.dx[i] = fixed(gx, one); t.dy[i] = fixed(gy, one);
    }
    const int tile = tileWidth(s);
    const uint64_t mask = (~0ull >> (63 - ((x1 - 1) / tile))) & (~0ull << (x0 / tile));
#ifdef C3D_FOOTPRINTS
    o.bounds[o.current].include(mask,i0,i1+1);
#endif
    for (int i = i0; i <= i1; ++i) { o.dirty[i] |= mask; ++o.first[i]; }
}

/** Linha do horizonte da projecao: com fundo, segue o recorte vertical. */
static inline float middleY(const State& s) { return s.view ? float(s.room->h) * 0.5f - float(s.cropY) : float(s.h) * 0.5f; }
static void project(const State& s, Projected& p, Vec v) {
    p.deep = v.z;
    if (v.z < kNear) { p.x = v.x; p.y = v.y; return; }
    const float k = 1.0f / v.z;
    p.x = float(s.w) * 0.5f + v.x * k * s.zoom;
    p.y = middleY(s) - v.y * k * s.zoom;
    p.z = min(kDepth * k * (s.bias ? 1.004f : 1.0f), 65000.0f);
}
static Vec unproject(const State& s, const Projected& p) {
    if (p.deep < kNear) return {p.x, p.y, p.deep};
    const float k = p.deep / s.zoom;
    return {(p.x - float(s.w) * 0.5f) * k, (middleY(s) - p.y) * k, p.deep};
}
static Vec toView(const State& s, Vec w) { w = w - s.eye; return {dot(w,s.right), dot(w,s.up), dot(w,s.fwd)}; }

constexpr float kGuard = 8000.0f; // pixels a partir do centro
/** Entrega o triangulo, recortando no plano proximo e na faixa de guarda. */
static void clipTri(const State& s, Batch& o, const Projected* const v[3], const float (*c)[3], uint32_t kind,
                    const TexCoords* tex = nullptr) {
    bool inside = true;
    int planes = 5;
#ifdef C3D_REFLECTIONS
    // A altura no mundo e linear na camera, inclusive atras do plano proximo.
    const auto height = [&](Vec p) {
        return s.eye.z - s.mirror.plane + p.x*s.right.z + p.y*s.up.z + p.z*s.fwd.z;
    };
    if (s.mirror.capturing) {
        int above = 0;
        for (int i = 0; i < 3; ++i) above += height(unproject(s,*v[i])) >= 0;
        if (!above) return;
        if (above != 3) { inside = false; planes = 6; }
    }
#endif
    const float cx = float(s.w) * 0.5f, cy = middleY(s);
    for (int i = 0; i < 3 && inside; ++i) {
        const Projected& p = *v[i];
        inside = p.deep >= kNear && upper(size(p.x - cx), size(p.y - cy)) < kGuard;
    }
    if (inside) { addTri(s, o, v, c, kind, tex); return; }
    struct Corner {
        Vec p; float c[3];
#ifdef C3D_TEXTURE_TRIS
        float uv[kAttributes];
#endif
    } ring[2][10];
    int n = 3, now = 0;
    for (int i = 0; i < 3; ++i) {
        ring[0][i].p = unproject(s, *v[i]);
        for (int j = 0; j < 3; ++j) ring[0][i].c[j] = c[i][j];
#ifdef C3D_TEXTURE_TRIS
        for (int j = 0; j < kAttributes; ++j) ring[0][i].uv[j] = tex ? tex->uv[i][j] : 0;
#endif
    }
    const float wide = kGuard * 0.99f / s.zoom;
    for (int plane = 0; plane < planes && n >= 3; ++plane) {
        const auto side = [&](const Vec& p) {
#ifdef C3D_REFLECTIONS
            if (plane == 5) return height(p);
#endif
            return plane == 0 ? p.z - kNear : plane == 1 ? wide * p.z - p.x : plane == 2 ? wide * p.z + p.x : plane == 3 ? wide * p.z - p.y : wide * p.z + p.y;
        };
        int m = 0;
        for (int i = 0; i < n; ++i) {
            const Corner &a = ring[now][i], &b = ring[now][(i + 1) % n];
            const float da = side(a.p), db = side(b.p);
            if (da >= 0) ring[now ^ 1][m++] = a;
            if ((da >= 0) != (db >= 0)) {
                const float k = da / (da - db);
                Corner& q = ring[now ^ 1][m++];
                q.p = a.p + (b.p - a.p) * k;
                for (int j = 0; j < 3; ++j) q.c[j] = a.c[j] + (b.c[j] - a.c[j]) * k;
#ifdef C3D_TEXTURE_TRIS
                for (int j = 0; j < kAttributes; ++j) q.uv[j] = a.uv[j] + (b.uv[j] - a.uv[j])*k;
#endif
            }
        }
        now ^= 1;
        n = m;
    }
    if (n < 3) return;
    Projected out[10];
    for (int i = 0; i < n; ++i) { Vec q = ring[now][i].p; q.z = max(q.z, kNear); project(s, out[i], q); }
    for (int i = 2; i < n; ++i) {
        const Projected* q[3] = {&out[0], &out[i-1], &out[i]};
        float tone[3][3];
        const int from[3] = {0, i - 1, i};
        for (int a = 0; a < 3; ++a) for (int j = 0; j < 3; ++j) {
            const float value = ring[now][from[a]].c[j];
#ifdef C3D_SHADERS
            if (kind >= ShaderKind) { tone[a][j] = value; continue; }
#endif
            tone[a][j] = clamp(value, 0.4f, 247.0f);
        }
#ifdef C3D_TEXTURE_TRIS
        if (tex) {
            TexCoords clipped;
            clipped.image = tex->image;
            for (int a = 0; a < 3; ++a) for (int j = 0; j < kAttributes; ++j)
                clipped.uv[a][j] = ring[now][from[a]].uv[j];
            addTri(s, o, q, tone, kind, &clipped);
            continue;
        }
#endif
        addTri(s, o, q, tone, kind);
    }
}
