// The addon supplies the same seeded primary branches used by FloraKernel.
// Keep the small crown mesh in the pack's PSRAM tail, outside both raster workers.
struct TreeRecipe {
    flora::Branching branches;
    float radius, flare, taper, lean, sag, leaf, progress;
    Vec x, y, z; // Godot local axes expressed in C3D space
    uint32_t seed;
    uint8_t wood[3], foliage[3], shape, flags;
};
static_assert(sizeof(TreeRecipe) == 140, "flora.v1");

struct TreeBuilder {
    const TreeRecipe& r;
    Mesh& m;
    Vertex* vertices;
    Face* faces;
    float reach = 0;
    static float sinRad(float a) { return sine(int(a * 10430.37835f)); }
    static float cosRad(float a) { return cosine(int(a * 10430.37835f)); }
    static void normalize(float& x, float& y, float& z) {
        Vec v = unit({x,y,z});
        x = v.x; y = v.y; z = v.z;
    }
    void vertex(Vec p, Vec n) {
        Vec v = (r.x*p.x + r.y*p.y + r.z*p.z) * max(.02f, r.progress);
        Vec d = unit(cross(r.y,r.z)*n.x + cross(r.z,r.x)*n.y + cross(r.x,r.y)*n.z);
        reach = max(reach, dot(v,v));
        auto q = [](float x) { return int16_t(clamp(x * 2048.f, -32767.f, 32767.f)); };
        vertices[m.verts++] = {q(v.x), q(v.y), q(v.z), int8_t(d.x*127), int8_t(d.y*127),
                               int8_t(d.z*127), 0, {0,0}};
    }
    void triangle(int a, int b, int c, const uint8_t* color, float shade) {
        auto channel = [shade](int k) { return uint8_t(min(255.f, k*shade + .5f)); };
        faces[m.faces++] = {uint16_t(a), uint16_t(b), uint16_t(c), channel(color[0]),
                            channel(color[1]), channel(color[2]), 0};
    }
    // Tapered trunk or bough, with no bottom cap at its attachment point.
    void stem(Vec a, Vec b, float radius, float tip, int sides) {
        Vec up = unit(b-a);
        Vec x = unit(cross(up, size(up.x) < .9f ? Vec{1,0,0} : Vec{0,0,1}));
        Vec z = cross(up,x);
        int first = m.verts;
        for (int layer=0; layer < (tip > 0 ? 2 : 1); ++layer) {
            for (int i=0; i<sides; ++i) {
                int angle = i*65536/sides;
                Vec d = x*cosine(angle) + z*sine(angle);
                vertex(layer ? b + d*tip : a + d*radius, d);
            }
        }
        int top = m.verts;
        vertex(b, up);
        for (int i=0; i<sides; ++i) {
            int u = first+i, v = first+(i+1)%sides;
            if (tip > 0) {
                triangle(u,v,u+sides,r.wood,.84f);
                triangle(v,v+sides,u+sides,r.wood,1);
                u += sides; v += sides;
            }
            triangle(u,v,top,r.wood,1);
        }
    }
    // Two staggered whorls. A narrow upper ring gives conifers their stepped crown.
    void canopy(Vec at, float radius, float height, int sides, int phase, bool cone, float tint) {
        int base = m.verts;
        vertex(at-Vec{0,height*.72f,0}, {0,-1,0});
        for (int j=0; j<2; ++j) {
            for (int i=0; i<sides; ++i) {
                int angle = phase + (2*i+j)*32768/sides;
                float k = j ? (cone ? .48f : .83f) : 1.f;
                Vec radial{cosine(angle),0,-sine(angle)};
                float h = j ? .47f : (cone ? -.52f : -.26f);
                vertex(at + radial*(k*radius) + Vec{0,h*height,0}, radial+Vec{0,j ? .72f : .02f,0});
            }
        }
        int top = m.verts;
        vertex(at+Vec{0,height,0}, {0,1,0});
        for (int i=0; i<sides; ++i) {
            int a = base+1+i, b = base+1+(i+1)%sides;
            triangle(base,b,a,r.foliage,tint*.62f);
            triangle(a,b,a+sides,r.foliage,tint*.82f);
            triangle(b,b+sides,a+sides,r.foliage,tint);
            triangle(a+sides,b+sides,top,r.foliage,tint*1.15f);
        }
    }
    void grow() {
        using B = flora::Branching;
        const B& p = r.branches;
        bool far = r.flags & 4, leaves = r.flags & 1, cone = r.shape == B::Conical;
        int count = far ? 4 : 6, sides = far ? 3 : 5;
        // Longest bough in each height band. Near and far use the same stream.
        struct Limb { Vec end; float t; };
        Limb limbs[6];
        unsigned occupied = 0;
        flora::Random rng(r.seed, 0), curve(r.seed, 0x43555256u);
        Vec top{curve.unit()-.5f, 0, curve.unit()-.5f};
        top = top*(p.height*r.lean*.76f);
        top.y = p.height;
        stem({},top,r.radius*r.flare,r.radius*r.taper,sides);
        p.sprout(rng, r.seed, B::Shape(r.shape), r.flags & 2, 4096, sinRad, cosRad, normalize,
            [&](float t, float ratio, float x, float y, float z, float length) {
                int slot = clamp(int(ratio*count),0,count-1);
                auto& limb = limbs[slot];
                Vec branch = Vec{x,y-r.sag*.225f,z}*length;
                if (!(occupied & (1u<<slot)) || dot(branch,branch) > dot(limb.end,limb.end)) {
                    limb = {branch,t};
                    occupied |= 1u<<slot;
                }
            });
        float spread = max(p.height*p.length, r.leaf);
        for (int i=0; i<count; ++i) {
            if (i == count/2) { m.splitVert = m.verts; m.splitFace = m.faces; }
            if (!(occupied & (1u<<i))) continue;
            auto& l = limbs[i];
            if (dot(l.end,l.end) < 1e-8f) continue;
            Vec a = top*l.t, b = a+l.end;
            float width = r.radius*(.39f-.2f*l.t);
            stem(a,b,width,0,3);
            if (!leaves) {
                stem(a+l.end*.61f, b+Vec{l.end.z*.35f,p.height*.12f,-l.end.x*.35f},width*.6f,0,3);
                continue;
            }
            float rad = max(r.leaf,spread*(.43f-.09f*l.t));
            Vec center = a+l.end*.78f;
            float height = rad*.94f;
            if (cone) {
                center = top*(p.start+(p.end-p.start)*(i+.4f)/count);
                rad = max(r.leaf,root(dot(l.end,l.end)));
                height = p.height*(far ? .245f : .215f);
            }
            center.y = max(center.y,height*.72f);
            canopy(center,rad,height,sides,int(r.seed & 65535)+i*25033,cone,.78f+.065f*i);
        }
        if (leaves) {
            float rad = max(r.leaf,spread*(cone ? .32f : .46f));
            float height = cone ? p.height*.20f : rad;
            canopy(top*(cone ? .87f : .93f),rad,height,sides,int(r.seed & 65535),cone,1.12f);
        }
        m.radius = root(reach)+.001f;
    }
};

static bool growFlora(Pack* pack) {
    auto* bytes = reinterpret_cast<uint8_t*>(pack);
    if (pack->meshes > (C3D_FLORA_START-8)/sizeof(Mesh)) return false;
    // Validate the whole table before writing a vertex. A damaged final
    // recipe must not leave a half-expanded pack for the next SetPack.
    uint32_t tail = C3D_FLORA_END, offset = C3D_FLORA_START;
    for (uint32_t i=0; i<pack->meshes; ++i) {
        const Mesh& m = pack->mesh[i];
        if (m.radius >= 0 && m.vertAt < C3D_FLORA_END) continue;
        if (m.clips || m.clipAt != offset || offset > C3D_FLORA_END-sizeof(TreeRecipe)) return false;
        const auto& r = *reinterpret_cast<const TreeRecipe*>(bytes+offset);
        unsigned capacity = (r.flags & 4) ? 64 : 128;
        if (m.radius < 0) {
            if (m.verts || m.faces) return false;
        } else if (m.vertAt != tail || m.faceAt != tail+capacity*sizeof(Vertex) ||
                   m.verts > capacity || m.faces > capacity*3/2) return false;
        tail += capacity*sizeof(Vertex) + (capacity*3/2)*sizeof(Face);
        offset += sizeof(TreeRecipe);
    }
    if (offset != C3D_FLORA_END || tail != C3D_FLORA_END+C3D_FLORA_RAM) return false;
    tail = C3D_FLORA_END;
    for (uint32_t i=0; i<pack->meshes; ++i) {
        Mesh& m = pack->mesh[i];
        if (m.radius >= 0 && m.vertAt < C3D_FLORA_END) continue;
        const auto& r = *reinterpret_cast<const TreeRecipe*>(bytes+m.clipAt);
        unsigned capacity = (r.flags & 4) ? 64 : 128;
        m.vertAt = tail;
        m.faceAt = tail + capacity*sizeof(Vertex);
        tail = m.faceAt + (capacity*3/2)*sizeof(Face);
        if (m.radius >= 0) continue;
        // Max near: 11 + 6*(4+12) + 12 = 119 vertices, 153 faces.
        // Max far:   7 + 4*(4+8) + 8 = 63 vertices, 81 faces.
        TreeBuilder{r,m,reinterpret_cast<Vertex*>(bytes+m.vertAt),
                    reinterpret_cast<Face*>(bytes+m.faceAt)}.grow();
    }
    return true;
}
