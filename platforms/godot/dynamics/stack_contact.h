// Box2D polygon pairs can rock from one corner onto the other. During
// that change Godot keeps the old pair of witnesses for one extra tick.
// Each row then has its own normal, even though the boxes share a face.
struct StackContact {
    struct Witness { b2Vec2 a,b,n,bias; b2Vec2 impulse{0,0}; };
    Witness point[2];
    unsigned char count=0, fresh=0, pixels=0;

    void update(b2Manifold& m,const b2Manifold& old,b2Transform a,b2Transform b) {
        // Work relative to A so tall world coordinates don't round the depth.
        b.p-=a.p;
        a.p.SetZero();
        b2WorldManifold wm;
        wm.Initialize(&m,a,0,b,0);
        b2ManifoldPoint rows[2];
        float depth[2];
        int size=0;
        for(int j=0;j<count;j++) {
            if(!(fresh & (1<<j)))continue;
            auto p=point[j];
            auto diff=b2Mul(a,p.a)-b2Mul(b,p.b);
            float d=b2Dot(diff,p.n);
            if(d<-.015f || b2Abs(b2Cross(diff,p.n))>.015f)continue;
            depth[size]=d;
            point[size]=p;
            rows[size++]=old.points[j];
        }
        fresh=0;
        for(int j=0;j<m.pointCount;j++) {
            float d=-wm.separations[j];
            if(d<=0)continue;
            auto offset=(.5f*d)*wm.normal;
            Witness p={b2MulT(a,wm.points[j]+offset),b2MulT(b,wm.points[j]-offset),wm.normal,{0,0}};
            int i=0;
            for(;i<size;i++)if((p.a-point[i].a).LengthSquared()<.0001f &&
                               (p.b-point[i].b).LengthSquared()<.0001f)break;
            auto row=m.points[j];
            if(i<size) {
                p.bias=point[i].bias;
                row.normalImpulse=rows[i].normalImpulse;
                row.tangentImpulse=rows[i].tangentImpulse;
            } else {
                if(count)row.normalImpulse=row.tangentImpulse=0;
                if(size<2)size++;
                else {
                    // Break ties in insertion order. Keep a recycled point
                    // when clipping moves the depth by at most one micron.
                    i=depth[0]<=depth[1]?0:1;
                    if(depth[i]+1e-6f>=d)continue;
                }
            }
            rows[i]=row;
            point[i]=p;
            depth[i]=d;
            fresh|=1<<i;
        }
        // Compact the active rows and their one-tick reuse mask together.
        unsigned mask=fresh;
        fresh=count=0;
        for(int j=0;j<size;j++)if(depth[j]>0) {
            if(mask & (1<<j))fresh|=1<<count;
            point[count]=point[j];
            m.points[count++]=rows[j];
        }
        if(count)m.pointCount=count;
    }
};
