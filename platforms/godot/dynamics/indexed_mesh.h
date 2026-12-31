// APP1 owns an immutable Q16.16 stream for the lifetime of the scene. Keep
// only coarse bounds in Bullet's arena, with no second copy of the vertices.
class IndexedMesh final : public btConcaveShape {
    static constexpr int batch = 32;
    struct Bounds { btVector3 lo, hi; };
    const int32_t *points, *indices;
    int faces, part;
    Bounds all, *groups;
    btVector3 scale{1,1,1};

    btVector3 point(int i) const {
        unsigned packed = uint32_t(indices[i >> 1]);
        const int32_t *v = points + 3 * ((packed >> (16 * (i & 1))) & 65535);
        return btVector3(v[0], v[1], v[2]) * (1.f / 65536);
    }
public:
    IndexedMesh(const int32_t *data, int slot) :
        points(data + 2), indices(points + 3 * data[0]), faces(data[1]), part(slot),
        groups(new Bounds[(faces + batch - 1) / batch]) {
        // Bullet 3.25 aliases CUSTOM_CONCAVE_SHAPE_TYPE to SDF and casts it
        // to btSdfCollisionShape. FAST uses the generic triangle callback.
        m_shapeType = FAST_CONCAVE_MESH_PROXYTYPE;
        m_collisionMargin = 0;
        for (int i=0; i<faces*3; ++i) {
            auto &b = groups[i/(3*batch)];
            auto v = point(i);
            if (!(i%(3*batch))) b.lo = b.hi = v;
            else { b.lo.setMin(v); b.hi.setMax(v); }
            if (!i) all.lo = all.hi = v;
            else { all.lo.setMin(v); all.hi.setMax(v); }
        }
    }
    ~IndexedMesh() override { delete[] groups; }
    void getAabb(const btTransform& t,btVector3& lo,btVector3& hi) const override {
        btTransformAabb(all.lo,all.hi,getMargin(),t,lo,hi);
    }
    bool triangle(int i, btVector3* out) const {
        if (unsigned(i)>=unsigned(faces)) return false;
        for (int j=0;j<3;j++) out[j]=point(3*i+j);
        return true;
    }
    void processAllTriangles(btTriangleCallback *callback,const btVector3& lo,const btVector3& hi) const override {
        for (int start=0; start<faces; start+=batch) {
            const auto &b=groups[start/batch];
            if (!TestAabbAgainstAabb2(lo, hi, b.lo, b.hi)) continue;
            for (int i=start; i<start+batch && i<faces; ++i) {
                btVector3 v[3];
                triangle(i,v);
                if (TestTriangleAgainstAabb2(v,lo,hi)) callback->processTriangle(v,part,i);
            }
        }
    }
    const char *getName() const override { return "C3DIndexedMesh"; }
    void setLocalScaling(const btVector3&) override {} // Baked at export.
    const btVector3& getLocalScaling() const override { return scale; }
    void calculateLocalInertia(btScalar,btVector3& inertia) const override { inertia.setZero(); }
};
