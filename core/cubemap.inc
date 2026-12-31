// APP1 stores cubemaps in Godot's +X,-X,+Y,-Y,+Z,-Z order.
static inline Vec godotAxes(Vec d) { return {-d.y,d.z,-d.x}; }

static inline uint16_t sampleCube(const uint16_t *pixels, int side, Vec d) {
    float x = size(d.x), y = size(d.y), z = size(d.z), u, v, major;
    int face;
    if (x >= y && x >= z) {
        if (!x) return 0;
        face = d.x < 0; major=x; u=face ? d.z : -d.z; v=-d.y;
    } else if (y >= z) {
        face = 2+(d.y < 0); major=y; u=d.x; v=d.y < 0 ? -d.z : d.z;
    } else {
        face = 4+(d.z < 0); major=z; u=d.z < 0 ? -d.x : d.x; v=-d.y;
    }
    const float k = (side*.5f)/major;
    int col = clamp(toInt(u*k + side*.5f),0,side-1);
    int row = clamp(toInt(v*k + side*.5f),0,side-1);
    return pixels[(face*side+row)*side+col];
}
#ifdef C3D_CUBE_SKY
static inline uint16_t cubeSky(Vec d) {
    static constexpr Vec axis[] = C3D_CUBE_TRANSFORM;
    return sampleCube(::envPixels,C3D_CUBE_SKY,axis[0]*d.x + axis[1]*d.y + axis[2]*d.z);
}
#endif

#ifdef C3D_METALS
struct Metal { float amount, roughness; uint32_t tint, emission, layers; };
static constexpr Metal metals[] = C3D_METALS;
static Vec cubeRGB(uint16_t c) {
    return {float(c>>11)*8, float((c>>5)&63)*4, float(c&31)*8};
}
#ifdef C3D_PROBES
struct Probe {
    Vec at, half, offset, axes[3];
    unsigned pixels, box;
    float intensity, blend;
    uint32_t receivers;
    Vec local(Vec d) const { return {dot(axes[0],d),dot(axes[1],d),dot(axes[2],d)}; }
};
static constexpr Probe probes[] = C3D_PROBES;
static inline float exitDistance(float p, float d, float half) {
    return size(d)<1.e-8f ? 1.e20f : ((d<0 ? -half : half)-p)/d;
}
#ifdef C3D_TEST
static bool ignoreProbes;
#endif
static float probeColor(Vec point, Vec ray, unsigned layers, Vec& color) {
#ifdef C3D_TEST
    if (ignoreProbes) return 0;
#endif
    const Probe* nearest = nullptr;
    float volume = 1.e30f, weight = 0;
    Vec local{};
    for (const auto& p : probes) {
        if (!(layers & p.receivers)) continue;
        Vec a=p.local(point-p.at), h=p.half;
        float distance=lower(h.x-size(a.x),lower(h.y-size(a.y),h.z-size(a.z)));
        if (distance<0 || h.x*h.y*h.z>=volume) continue;
        nearest=&p; local=a; volume=h.x*h.y*h.z;
        weight=p.blend>0 ? lower(1.f,distance/p.blend) : 1.f;
    }
    if (!nearest) return 0;
    const Probe& p=*nearest;
    Vec d=p.local(ray);
    if (p.box) {
        float t=lower(exitDistance(local.x,d.x,p.half.x),
                lower(exitDistance(local.y,d.y,p.half.y),exitDistance(local.z,d.z,p.half.z)));
        d=local+d*t-p.offset;
    }
    color=cubeRGB(sampleCube(::envPixels+p.pixels,C3D_PROBE_SIDE,d))*p.intensity;
    return weight;
}
#endif
static void reflectMetal(const State& s, const Mat& basis, const Vertex& q, const Metal& m, float* lit) {
    Vec point=place(basis,Vec{float(q.x),float(q.y),float(q.z)}*(1.f/2048));
    Vec n=turn(basis,{float(q.nx),float(q.ny),float(q.nz)}), incident=point-s.eye;
    if (dot(n,n)<1.e-8f) return;
    Vec ray=godotAxes(incident-n*(2.f*dot(n,incident)/dot(n,n)));
    Vec light{};
    float weight=0;
#ifdef C3D_PROBES
    weight=probeColor(godotAxes(point),ray,m.layers,light);
#endif
#ifdef C3D_CUBE_SKY
    if (weight<1) light=light*weight+cubeRGB(cubeSky(ray))*(1-weight);
    weight=1;
#endif
    // Approximate roughness by fading the reflection into the diffuse result.
    float factor=m.amount*(1-m.roughness*m.roughness)*weight;
    const float rgb[]={light.x,light.y,light.z};
    for (int c=0; c<3; ++c) {
        int shift=16-c*8;
        float value=rgb[c]*float(m.tint>>shift&255)/255.f+float(m.emission>>shift&255);
        lit[c]+=factor*(lower(247.f,value*s.fade/256.f)-lit[c]);
    }
}
#endif
