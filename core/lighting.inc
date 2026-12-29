// Uma unica equacao de luz para o caminho dinamico e o cache estatico.
struct Lighting {
    struct Local { Vec up, lamp[kLights]; const Mat* joint; };
    const Light* lamp[kLights];
    int lamps = 0;
    float unitSize, fade, tint[3], haze[3];

    void init(const State& s, const Object& o) {
        unitSize = o.worldScale * (1.0f/2048.0f);
        fade = float(s.fade) * (255.0f/256.0f);
        for (const Light& l : s.light) if (l.r + l.g + l.b > 0) lamp[lamps++] = &l;
        for (int i = 0; i < 3; ++i) tint[i] = s.gamma[o.tint >> (16-8*i) & 255] * fade;
        haze[0] = root(s.fog.x)*fade; haze[1] = root(s.fog.y)*fade; haze[2] = root(s.fog.z)*fade;
    }
    void prepare(Local& at, const Mat& j, const Object& o) const {
        at.joint = &j;
        const float k = 1.0f / (o.worldScale * o.worldScale) * 2048.0f;
        for (int l = 0; l < lamps; ++l) {
            const bool sun = lamp[l]->kind == DirectionalLight;
            const Vec d = sun ? lamp[l]->direction : lamp[l]->pos - j.o;
            at.lamp[l] = Vec{dot(d, j.x), dot(d, j.y), dot(d, j.z)} *
                         (sun ? -1.0f / (127.0f * o.worldScale) : k);
        }
        at.up = Vec{j.x.z, j.y.z, j.z.z} * (0.25f / (127.0f * o.worldScale));
    }
    void shine(const State& s, const Local& at, const Vertex& q, float depth, Shading& p) const {
        const float area = unitSize * unitSize;
        const Vec w = {float(q.x), float(q.y), float(q.z)}, n = {float(q.nx), float(q.ny), float(q.nz)};
        const float sky = 0.75f + dot(n, at.up);
        float red = s.ambient.x * sky, green = s.ambient.y * sky, blue = s.ambient.z * sky;
        for (int k = 0; k < lamps; ++k) {
            const Light& l = *lamp[k];
            float power;
            if (l.kind == DirectionalLight) {
                power = dot(n, at.lamp[k]);
                if (power <= 0) continue;
            } else {
                const Vec d = at.lamp[k] - w;
                const float dist = dot(d, d) * area + 0.05f;
                const float facing = dot(d, n) * (unitSize * 0.8f / 127.0f) * (1.0f / root(dist)) + 0.2f;
                if (facing <= 0) continue;
                power = facing / dist;
                if (l.kind == SpotLight) {
                    // So o holofote precisa do raio no mundo. A regularizacao
                    // da distancia nao deve alargar o cone junto da origem.
                    const Vec ray = turn(*at.joint, d);
                    const float len = root(dot(ray,ray));
                    const float axis = -dot(ray,l.direction);
                    if (axis <= l.outer * len) continue;
                    if (axis < l.inner * len) {
                        const float t = (axis / len - l.outer) * l.invWidth;
                        power *= t*t*(3.0f - 2.0f*t);
                    }
                }
            }
            red += l.r * power; green += l.g * power; blue += l.b * power;
        }
        // Raiz como gama 2, uma vez por vertice: raiz(cor*luz) = raiz(cor)*raiz(luz).
        p.r = root(red) * fade; p.g = root(green) * fade; p.b = root(blue) * fade;
        p.fog = s.fogFar > 0 ? clamp(depth / s.fogFar, 0.0f, 1.0f) : 0;
    }
    void color(const State& s, const Face& face, const uint8_t* rgb, const Shading& p, float* out,
               bool fogAfterTexture = false) const {
        const uint8_t material[] = {face.r, face.g, face.b8};
#ifdef C3D_VERTEX_RGB
        const uint8_t* albedo = (face.flags & FaceVertexRGB) ? rgb : material;
#else
        (void)rgb;
        const uint8_t* albedo = material;
#endif
        const float diffuse[] = {(face.flags & FaceGlow) ? fade : p.r,
                                 (face.flags & FaceGlow) ? fade : p.g,
                                 (face.flags & FaceGlow) ? fade : p.b};
        for (int k = 0; k < 3; ++k) {
            float t = s.gamma[albedo[k]] * diffuse[k] + tint[k];
            if (!fogAfterTexture && p.fog > 0) t += (haze[k] - t) * p.fog;
            out[k] = lower(upper(t, 0.4f), 247.0f);
        }
    }
};

/** Reserva 12 bytes por vertice no bloco do chamador. O bloco deve ficar
 *  vivo ate a invalidacao. Zero = usar a iluminacao dinamica. */
template<bool Mixed = false>
static inline size_t cacheLighting(State& s, unsigned index, void* dst, size_t bytes) {
    if (index >= kObjects) return 0;
    Object& o = s.object[index];
    o.baked = nullptr;
#ifdef C3D_SHADERS
    if (o.shader.id) return 0;
#endif
    if (!dst || uintptr_t(dst) % alignof(Lit) || !s.pack || o.mesh < 0 ||
        o.clip >= 0 || o.parent >= 0 || s.fogFar > 0) return 0;
    const Mesh& m = s.pack->mesh[o.mesh];
    if (m.bones != 1 || !m.faces || !m.verts || m.verts > kVerts || m.verts > bytes/sizeof(Lit)) return 0;
    const auto* base = reinterpret_cast<const uint8_t*>(s.pack);
    const auto* v = reinterpret_cast<const Vertex*>(base + m.vertAt);
    const auto* f = reinterpret_cast<const Face*>(base + m.faceAt);
    auto* out = static_cast<Lit*>(dst);
    const auto same = [](const Face& a, const Face& b) {
        return !((a.flags ^ b.flags) & (FaceVertexRGB|FaceGlow)) &&
               a.r == b.r && a.g == b.g && a.b8 == b.b8;
    };
    if constexpr (Mixed) {
        // Durante o preparo, o proprio destino guarda a face de cada vertice.
        // Se duas faces incompativeis compartilham um vertice, usar luz dinamica.
        for (unsigned i = 0; i < m.verts; ++i) out[i].rgb[0] = -1;
        for (unsigned i = 0; i < m.faces; ++i) {
            const unsigned corners[] = {f[i].a, f[i].b, f[i].c};
            for (unsigned k : corners) {
                if (k >= m.verts) return 0;
                const int prev = int(out[k].rgb[0]);
                if (prev >= 0 && !same(f[i],f[prev])) return 0;
                out[k].rgb[0] = float(i);
            }
        }
    } else {
        for (unsigned i = 1; i < m.faces; ++i) if (!same(f[i],*f)) return 0;
    }
    pose(s,index);
    Lighting light;
    Lighting::Local local;
    light.init(s,o);
    light.prepare(local,s.joint[index][0],o);
    const auto* rgb = vertexColors(base, m);
    for (unsigned i = 0; i < m.verts; ++i) {
        const Face* material = f;
        if constexpr (Mixed) {
            const int face = int(out[i].rgb[0]);
            if (face < 0) continue;
            material += face;
        }
        Shading p{};
        if (!(material->flags & FaceGlow)) light.shine(s,local,v[i],0,p);
        light.color(s,*material,(material->flags & FaceVertexRGB) ? rgb + 3*i : rgb,p,out[i].rgb);
    }
    o.baked = out;
    return m.verts * sizeof(Lit);
}
