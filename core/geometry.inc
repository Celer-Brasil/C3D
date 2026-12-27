static void shadow(const State& s, Batch& b, const Object& o, Vec center) {
    // Duas elipses no piso: penumbra e nucleo.
    for (int ring = 0; ring < 2; ++ring) {
        Projected rim[12];
        const float r = o.shadow * (ring ? 0.68f : 1.0f);
        for (int i = 0; i < 12; ++i) {
            Projected& p = rim[i];
            const Vec q = toView(s, center + Vec{cosine(i * 5461) * r, sine(i * 5461) * r, 0});
            if (q.z < kNear) return;
            project(s, p, q);
        }
        const float none[3][3] = {{0, 0, 0}, {0, 0, 0}, {0, 0, 0}};
        for (int i = 2; i < 12; ++i) {
            const Projected* q[3] = {&rim[0], &rim[i-1], &rim[i]};
            clipTri(s, b, q, none, Shade);
        }
    }
}

static void mesh(const State& s, Batch& b, int index, int half) {
    const Object& o = s.object[index];
    const Mesh& m = s.pack->mesh[o.mesh];
    const Mat* joint = s.joint[index];
    const float reach = m.radius * o.scale;
    const Vec middle = toView(s, joint[0].o);
    if (middle.z < kNear - reach) return;
    const float wide = max(middle.z, kNear) / s.zoom;
    if ((middle.x < 0 ? -middle.x : middle.x) - reach * 1.5f > float(s.w) * 0.5f * wide ||
        (middle.y < 0 ? -middle.y : middle.y) - reach * 1.5f > float(s.h) * 0.5f * wide) return;
    const auto* base = reinterpret_cast<const uint8_t*>(s.pack);
    const auto* v = reinterpret_cast<const Vertex*>(base + m.vertAt);
    const auto* f = reinterpret_cast<const Face*>(base + m.faceAt);
    const float fade = float(s.fade) * (255.0f/256.0f);
    const uint32_t count = min(m.verts, uint32_t(kVerts));
    const uint32_t v0 = half ? min(m.splitVert, count) : 0, v1 = half ? count : min(m.splitVert, count);
    const uint32_t f0 = half ? m.splitFace : 0, f1 = half ? m.faces : m.splitFace;
    // Tudo no espaco do osso: uma matriz por vertice leva direto a camera, e
    // as luzes vem ate ele. A unidade local e 1/2048 m.
    const float unitSize = o.scale * (1.0f/2048.0f), area = unitSize * unitSize;
    struct Local { Vec up, lamp[kLights]; } local[kBones];
    const Light* lamp[kLights];
    int lamps = 0;
    for (const Light& l : s.light) if (l.r + l.g + l.b > 0) lamp[lamps++] = &l;
    Mat to{};
    for (uint32_t i = v0, last = ~0u; i < v1; ++i) {
        if (v[i].bone != last) {
            last = v[i].bone;
            const Mat& j = joint[last];
            const auto axis = [&](Vec a) { return Vec{dot(a, s.right), dot(a, s.up), dot(a, s.fwd)} * (1.0f/2048.0f); };
            to = {axis(j.x), axis(j.y), axis(j.z), toView(s, j.o)};
            const float k = 1.0f / (o.scale * o.scale) * 2048.0f;
            for (int l = 0; l < lamps; ++l) {
                const Vec d = lamp[l]->pos - j.o;
                local[last].lamp[l] = Vec{dot(d, j.x), dot(d, j.y), dot(d, j.z)} * k;
            }
            local[last].up = Vec{j.x.z, j.y.z, j.z.z} * (0.25f / (127.0f * o.scale));
        }
        Projected& p = b.point[i];
        p.r = -1;
        project(s, p, place(to, {float(v[i].x), float(v[i].y), float(v[i].z)}));
    }
    const auto shine = [&](Projected& p, const Vertex& q) {
        const Local& at = local[q.bone];
        const Vec w = {float(q.x), float(q.y), float(q.z)}, n = {float(q.nx), float(q.ny), float(q.nz)};
        const float sky = 0.75f + dot(n, at.up);
        float red = s.ambient.x * sky, green = s.ambient.y * sky, blue = s.ambient.z * sky;
        for (int k = 0; k < lamps; ++k) {
            const Vec d = at.lamp[k] - w;
            const float dist = dot(d, d) * area + 0.05f;
            // Meio Lambert: o lado oposto ainda recebe um pouco do ambiente.
            const float facing = dot(d, n) * (unitSize * 0.8f / 127.0f) * (1.0f / root(dist)) + 0.2f;
            if (facing <= 0) continue;
            const float power = facing / dist;
            const Light& l = *lamp[k];
            red += l.r * power; green += l.g * power; blue += l.b * power;
        }
        // Raiz como gama 2, uma vez por vertice: raiz(cor*luz) = raiz(cor)*raiz(luz).
        p.r = root(red) * fade; p.g = root(green) * fade; p.b = root(blue) * fade;
        p.fog = s.fogFar > 0 ? clamp(p.deep / s.fogFar, 0.0f, 1.0f) : 0;
    };
    const int before = b.count;
    const auto channel = [&](int shift) { return s.gamma[o.tint >> shift & 255] * fade; };
    const float tint[3] = {channel(16), channel(8), channel(0)};
    const float haze[3] = {root(s.fog.x) * fade, root(s.fog.y) * fade, root(s.fog.z) * fade};
    for (uint32_t i = f0; i < f1; ++i) {
        if (min(f[i].a, min(f[i].b, f[i].c)) < v0 || max(f[i].a, max(f[i].b, f[i].c)) >= v1) continue;
        const uint16_t corner[3] = {f[i].a, f[i].b, f[i].c};
        const Projected* p[3] = {&b.point[corner[0]], &b.point[corner[1]], &b.point[corner[2]]};
        const int front = (p[0]->deep >= kNear) + (p[1]->deep >= kNear) + (p[2]->deep >= kNear);
        if (!front) continue;
        if (!(f[i].flags & FaceDouble)) {
            // Na tela o y desce: a frente tem area negativa. Recortados, pelo volume.
            if (front == 3) {
                if ((p[1]->x - p[0]->x) * (p[2]->y - p[0]->y) - (p[1]->y - p[0]->y) * (p[2]->x - p[0]->x) >= 0) continue;
            } else {
                const Vec q = unproject(s, *p[0]);
                if (dot(cross(unproject(s, *p[1]) - q, unproject(s, *p[2]) - q), q) <= 0) continue;
            }
        }
        // So chega aqui quem aparece: iluminar os vertices que ainda faltam.
        for (const uint16_t k : corner) if (b.point[k].r < 0) shine(b.point[k], v[k]);
        const float base[3] = {s.gamma[f[i].r], s.gamma[f[i].g], s.gamma[f[i].b8]};
        const bool glow = f[i].flags & FaceGlow;
        float lit[3][3];
        for (int j = 0; j < 3; ++j) for (int k = 0; k < 3; ++k) {
            float albedo = base[k];
#ifdef C3D_VERTEX_RGB
            // RGB linear logo depois do vetor de vertices da malha.
            if (f[i].flags & FaceVertexRGB)
                albedo = s.gamma[reinterpret_cast<const uint8_t*>(v + m.verts)[3 * corner[j] + k]];
#endif
            float t = albedo * (glow ? fade : (&p[j]->r)[k]) + tint[k];
            if (p[j]->fog > 0) t += (haze[k] - t) * p[j]->fog;
            // O teto deixa folga para o pontilhado; o piso, para o arredondamento.
            lit[j][k] = lower(upper(t, 0.4f), 247.0f);
        }
        clipTri(s, b, p, lit, Solid);
    }
    b.visible += b.count - before;
}

static void bin(State& s) {
    uint32_t total = 0;
    const int strips = (s.h + kStrip - 1) / kStrip;
    for (int i = 0; i < strips; ++i) s.first[i] = total += s.batch[0].first[i] + s.batch[1].first[i];
    s.first[strips] = total;
    // De tras para diante: cada faixa termina na ordem de envio, com os
    // triangulos da primeira lista (que tem as sombras) antes.
    for (int b = 1; b >= 0; --b) for (int i = s.batch[b].count - 1; i >= 0; --i) {
        const uint32_t rows = s.batch[b].rows[i];
        for (uint32_t k = (rows >> 16) / kStrip, e = ((rows & 0xffff) - 1) / kStrip; k <= e; ++k) s.ref[--s.first[k]] = uint16_t(b << 15 | i);
    }
}

struct Share { State* s; int batch; };
static void geometry(void* arg) {
    const auto& job = *static_cast<Share*>(arg);
    State& s = *job.s;
    Batch& b = s.batch[job.batch];
    for (auto& v : b.dirty) v = 0;
    for (auto& v : b.first) v = 0;
    b.refs = 0;
    b.count = b.visible = b.dropped = 0;
    if (!job.batch) for (int i = 0; i < kObjects; ++i) {
        const Object& o = s.object[i];
        if (o.mesh < 0 || o.shadow <= 0 || (s.only >= 0 && s.only != i)) continue;
        shadow(s, b, o, {s.joint[i][0].o.x, s.joint[i][0].o.y, o.pos.z + 0.01f});
    }
    for (int i = 0; i < s.shownCount; ++i) mesh(s, b, s.order[i], job.batch);
}
