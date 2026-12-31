// APP1 levels have fixed lights. Radial and angular curves are shared
// across identical Godot settings and sampled on the same 0..1 domain.
struct SceneLamp {
    Vec pos, axis, energy;
    float power, invRange, cone;
    int radial, angular;
    bool casts;
#ifdef C3D_LIVE_OMNI
    float referenceRangeInv;
#endif

    static float sample(int index, float t) {
        static constexpr float curves[][33] = C3D_LIGHT_CURVES;
        const float f = clamp(t, 0.0f, 1.0f) * 32;
        int i = min(toInt(f), 31);
        const auto* p = curves[index] + i;
        return p[0] + (p[1] - p[0]) * (f - i);
    }
    // Direction from the receiver to the source. The same cutoff is used
    // for shading and deciding whether an object can cast a contact shadow.
    float incident(Vec point, Vec& dir) const {
        if (radial < 0) {
            dir = axis * -1;
            return 1;
        }
        const Vec delta = pos - point;
        const float d2 = dot(delta, delta);
        if (d2 * invRange * invRange >= 1 || d2 < 1e-10f) return 0;
        const float d = root(d2);
        dir = delta * (1.0f / d);
#ifdef C3D_LIVE_OMNI
        if (angular < 0) {
            float t2 = d2 * invRange * invRange;
            float cutoff = 1 - t2 * t2;
            return sample(radial, d * referenceRangeInv) * cutoff * cutoff;
        }
#endif
        float amount = sample(radial, d * invRange);
        if (angular >= 0)
            amount *= sample(angular, (1 + dot(dir, axis)) * cone);
        return amount;
    }
};
#if defined(C3D_LIVE_OMNI) || defined(C3D_LIVE_SUN)
// APP1 owns one raster arena. Poses are committed before either core draws.
static SceneLamp sceneLights[] = C3D_SCENE_LIGHTS;
#else
static constexpr SceneLamp sceneLights[] = C3D_SCENE_LIGHTS;
#endif
constexpr int sceneLightCount = sizeof(sceneLights)/sizeof(SceneLamp);
static_assert(sceneLightCount <= 32);
static void resetLights(State& s) {
    s.lampShadows = 0;
    for (int i = 0; i < sceneLightCount; ++i) {
        s.lampPower[i] = sceneLights[i].power;
        if (sceneLights[i].casts) s.lampShadows |= 1u << i;
    }
}

#ifdef C3D_CLEARCOAT
struct Coating { float amount, width; };
static constexpr Coating coatings[] = C3D_CLEARCOAT;
static_assert(sizeof(coatings) / sizeof(Coating) <= kObjects);
#endif
#ifdef C3D_GLOSS
struct Gloss { float f0, alpha; };
static constexpr Gloss finishes[] = C3D_GLOSS;
static_assert(sizeof(finishes)/sizeof(Gloss) <= kObjects);

// Store one incident ray per static vertex. A moving camera changes only
// the view term. A light edit rebuilds this cache along with diffuse light.
static void cacheGloss(const State& s, const Mat& basis, const Vertex& q, Lit& t) {
    Vec point = place(basis, Vec{float(q.x),float(q.y),float(q.z)} * (1.0f/2048));
    Vec normal = turn(basis, Vec{float(q.nx),float(q.ny),float(q.nz)} * (1.0f/127));
    float best = 0;
    for (int i = 0; i < sceneLightCount; ++i) {
        const auto& lamp = sceneLights[i];
        Vec dir;
        float energy = s.lampPower[i] * lamp.incident(point, dir);
        if (energy <= 0) continue;
        float weight = energy * dot(normal, dir) * dot(lamp.energy, {.2126f,.7152f,.0722f});
        if (weight <= best) continue;
        best = weight;
        t.specular = energy;
        t.lamp = i;
        t.lx = int(dir.x*127); t.ly = int(dir.y*127); t.lz = int(dir.z*127);
    }
}

static float highlightGGX(Gloss mat, Vec n, Vec l, Vec v) {
    float nl = dot(n, l), nv = dot(n, v);
    if (nl <= 0 || nv <= 0) return 0;
    float vh2 = clamp(.5f + .5f*dot(l,v), 1e-5f, 1.f);
    float nh2 = lower(1.f, .25f*(nl+nv)*(nl+nv)/vh2);
    float a = mat.alpha, d = 1.f + (a*a - 1.f)*nh2;
    float visibility = 2.f*nv*nl*(1.f-a) + a*(nv+nl);
    float f = 1.f - root(vh2), f2 = f*f;
    float fresnel = mat.f0 + (1.f - mat.f0)*f2*f2*f;
    return fresnel * a*a * nl / (2.f * d*d * visibility);
}
#endif
static Vec sceneIrradiance(const State& s, Vec point, Vec normal
#ifdef C3D_CLEARCOAT
                           , Vec eye, Coating coat, float& highlight
#endif
                           ) {
#ifdef C3D_CLEARCOAT
    highlight = 0;
    const Vec view = coat.amount > 0 ? unit(eye - point) : Vec{};
#endif
    Vec color = s.ambient * (0.75f + 0.25f * normal.z);
    for (int i = 0; i < sceneLightCount; ++i) {
        const auto& lamp = sceneLights[i];
        if (s.lampPower[i] <= 0) continue;
        Vec dir;
        const float energy = lamp.incident(point, dir) * s.lampPower[i];
        if (energy <= 0) continue;
        const float cosine = dot(normal, dir);
        if (cosine <= 0) continue;
        color = color + lamp.energy * (cosine * energy);
#ifdef C3D_CLEARCOAT
        if (coat.amount > 0) {
            const float angle = upper(0.0f, 1 - dot(normal,unit(dir+view)));
            const float width = 1 + angle * coat.width;
            const float light = dot(lamp.energy,{0.2126f,0.7152f,0.0722f});
            highlight += coat.amount * light * energy * cosine / (width * width);
        }
#endif
    }
    return color;
}
