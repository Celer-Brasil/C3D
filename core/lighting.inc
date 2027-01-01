// Uma unica equacao de luz para o caminho dinamico e o cache estatico.
#ifdef C3D_SCENE_LIGHTS
#include "scene_lights.inc"
#endif
static inline float displayChannel(float value, bool textured) {
#ifdef C3D_TONE_CURVE
    if (!textured) {
        static constexpr uint8_t curve[] = C3D_TONE_CURVE;
        value = curve[clamp(toInt(value + .5f), 0, 1023)];
    }
#else
    (void)textured;
#endif
    return lower(upper(value, .4f), 247.f);
}
#ifdef C3D_GLOSS
static void shadeGloss(const State& s, const Mat& joint, const Vertex& q,
                       const Lit& entry, Gloss finish, Shading& shade) {
    Vec view = s.eye - place(joint, Vec{float(q.x),float(q.y),float(q.z)} * (1.0f/2048));
    Vec n = turn(joint, Vec{float(q.nx),float(q.ny),float(q.nz)} * (1.0f/127));
    Vec l = Vec{float(entry.lx),float(entry.ly),float(entry.lz)} * (1.0f/127);
    float power = entry.specular * highlightGGX(finish, n, l, unit(view));
    Vec rgb = sceneLights[entry.lamp].energy * power;
    shade.r = displayChannel(root(entry.rgb[0] + rgb.x), false);
    shade.g = displayChannel(root(entry.rgb[1] + rgb.y), false);
    shade.b = displayChannel(root(entry.rgb[2] + rgb.z), false);
}
#endif
#ifdef C3D_LANTERN
/** Quem carrega a lanterna fica atras da lente. Os demais entram se tocarem o cone. */
__attribute__((noinline)) static bool lanternReaches(const State& s, const Object& o) {
    const Lantern& t = s.lantern;
    const int index = int(&o-s.object);
    if (index == t.slot || (o.parent >= 0 && o.parent == t.slot)) return false;
    const Vec d = s.joint[index][0].o-t.origin;
    const float margin = 1.3f*o.worldScale, along = d.x*t.ahead.x+d.y*t.ahead.y;
    const float side = d.x*t.ahead.y-d.y*t.ahead.x;
    return along > -margin && size(side) < upper(along,0.0f)*t.outer+margin;
}
#endif
struct Lighting {
#ifdef C3D_SCENE_LIGHTS
    struct Local { const Mat* joint; };
#ifdef C3D_CLEARCOAT
    Coating coat;
#endif
#else
    struct Local { Vec up, lamp[kLights]; const Mat* joint; };
    const Light* lamp[kLights];
    int lamps = 0;
    float unitSize;
#endif
    float fade, tint[3], haze[3];

    void init(const State& s, const Object& o) {
#ifdef C3D_CLEARCOAT
        coat = coatings[&o - s.object];
#endif
        fade = float(s.fade) * (255.0f/256.0f);
#ifdef C3D_EXPOSURE
        fade *= C3D_EXPOSURE;
#endif
#ifndef C3D_SCENE_LIGHTS
        unitSize = o.worldScale * (1.0f/2048.0f);
        for (const Light& l : s.light) if (l.r + l.g + l.b > 0) {
#ifdef C3D_LANTERN
            if (&l == s.light+kLights-1 && !lanternReaches(s,o)) continue;
#endif
            lamp[lamps++] = &l;
        }
#endif
        for (int i = 0; i < 3; ++i) tint[i] = s.gamma[o.tint >> (16-8*i) & 255] * fade;
        haze[0] = root(s.fog.x)*fade; haze[1] = root(s.fog.y)*fade; haze[2] = root(s.fog.z)*fade;
    }
    void prepare(Local& at, const Mat& j, const Object& o) const {
        at.joint = &j;
#ifdef C3D_SCENE_LIGHTS
        (void)o;
#else
        const float k = 1.0f / (o.worldScale * o.worldScale) * 2048.0f;
        for (int l = 0; l < lamps; ++l) {
            const bool sun = lamp[l]->kind == DirectionalLight;
            const Vec d = sun ? lamp[l]->direction : lamp[l]->pos - j.o;
            at.lamp[l] = Vec{dot(d, j.x), dot(d, j.y), dot(d, j.z)} *
                         (sun ? -1.0f / (127.0f * o.worldScale) : k);
        }
        at.up = Vec{j.x.z, j.y.z, j.z.z} * (0.25f / (127.0f * o.worldScale));
#endif
    }
    void shine(const State& s, const Local& at, const Vertex& q, float depth, Shading& p) const {
#ifdef C3D_SCENE_LIGHTS
        Vec point = place(*at.joint, Vec{float(q.x),float(q.y),float(q.z)} * (1.0f/2048));
        Vec normal = turn(*at.joint, Vec{float(q.nx),float(q.ny),float(q.nz)} * (1.0f/127));
#ifdef C3D_CLEARCOAT
        const Vec light = sceneIrradiance(s, point, normal, s.eye, coat, p.coat);
        p.coat = lower(240.0f, p.coat * fade * 2.0f);
#else
        const Vec light = sceneIrradiance(s, point, normal);
#endif
        const float red = light.x, green = light.y, blue = light.z;
#else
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
#endif
        // Raiz como gama 2, uma vez por vertice: raiz(cor*luz) = raiz(cor)*raiz(luz).
        p.r = root(red) * fade; p.g = root(green) * fade; p.b = root(blue) * fade;
        p.fog = s.fogFar > 0 ? clamp(depth / s.fogFar, 0.0f, 1.0f) : 0;
    }
    void color(const State& s, const Face& face, const uint8_t* rgb, const Shading& p, float* out,
               bool fogAfterTexture = false, bool keepLinear = false) const {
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
            out[k] = keepLinear ? t*t : displayChannel(t, face.flags >> 3);
        }
    }
};

/** Reserva sizeof(Lit) bytes por vertice no bloco do chamador. O bloco deve ficar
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
        bool glossy = false;
#ifdef C3D_GLOSS
        out[i].specular = 0;
        if (index < sizeof(finishes)/sizeof(Gloss) && finishes[index].f0 > 0 &&
            !(material->flags & FaceGlow) && !(material->flags >> 3)) {
            cacheGloss(s, *local.joint, v[i], out[i]);
            out[i].specular *= light.fade * light.fade;
            glossy = out[i].specular > 0;
        }
#endif
        Shading p{};
        if (!(material->flags & FaceGlow)) light.shine(s,local,v[i],0,p);
        light.color(s,*material,(material->flags & FaceVertexRGB) ? rgb + 3*i : rgb,p,out[i].rgb,false,glossy);
    }
    o.baked = out;
    return m.verts * sizeof(Lit);
}
