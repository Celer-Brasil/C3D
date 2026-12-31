#pragma once
// Scratch is owned by the caller until the next query. Never hold a pointer
// to a Bullet manifold or Box2D fixture across a simulation step.
struct QueryHit {
    int id, shape, face;
    float p[3], n[3], fraction, separation=0;
};
static QueryHit results[64];
static int numResults, resultLimit, hitShape, hitFace;
static uint32_t exclusions[capacity/32];

static bool accepts(int id) {
    return bodies[id].space==reg[18] && id!=reg[7] && (reg[7]<0 || !ignores(id,reg[7])) && !(exclusions[id>>5] & (1u<<(id&31))) &&
        (bodies[id].layer & reg[6]) && (reg[8] & (bodies[id].type==3?2:1));
}

static void record(QueryHit h) {
    // A single shape can generate multiple triangle hits or contact points.
    for(int i=0;i<numResults;i++) {
        if(results[i].id==h.id && results[i].shape==h.shape) {
            if(results[i].fraction<=h.fraction) return;
            --numResults;
            for(int j=i;j<numResults;j++) results[j]=results[j+1];
            break;
        }
    }
    int i=numResults;
    if(i==resultLimit) {
        if(results[i-1].fraction<=h.fraction) return;
        --i;
    } else ++numResults;
    while(i && results[i-1].fraction>h.fraction) {
        results[i]=results[i-1];
        --i;
    }
    results[i]=h;
}

static int selectHit(int i) {
    if(unsigned(i)>=unsigned(numResults)) return 0;
    const auto& h=results[i];
    for(int j=0;j<3;j++) { hit[j]=h.p[j]; hit[j+3]=h.n[j]; }
    hit[6]=h.fraction;
    hitShape=h.shape;
    hitFace=h.face;
    reg[59]=q(h.separation);
    return h.id+1;
}

#ifdef C3D_BOX
// Only a polygon query allocates scratch. A b2SimplexCache index is a byte.
static b2Vec2* queryPoints;
static int pointCapacity,pointCount;
static int shape2(b2Fixture* fixture) { return int(fixture->GetUserData().pointer>>17); }
struct Query2 final : b2QueryCallback, b2RayCastCallback {
    b2DistanceProxy probe;
    b2Transform start;
    b2Vec2 delta;
    bool point;
    float ReportFixture(b2Fixture* fixture,const b2Vec2& p,const b2Vec2& n,float fraction) override {
        int id=fixture->GetBody()->GetUserData().pointer;
        if(!accepts(id)) return -1;
        record({id,shape2(fixture),-1,{p.x,p.y,0},{n.x,n.y,0},fraction});
        return fraction;
    }
    bool ReportFixture(b2Fixture* fixture) override {
        int id=fixture->GetBody()->GetUserData().pointer;
        if(!accepts(id)) return true;
        b2Vec2 p=start.p,n(0,0);
        float fraction=0,separation=0;
        if(point) {
            if(!fixture->TestPoint(p)) return true;
        } else {
            b2ShapeCastInput cast;
            cast.proxyA.Set(fixture->GetShape(),0);
            cast.proxyB=probe;
            cast.transformA=fixture->GetBody()->GetTransform();
            cast.transformB=start;
            cast.translationB=delta;
            b2DistanceInput input;
            input.proxyA=cast.proxyA; input.proxyB=probe;
            input.transformA=cast.transformA; input.transformB=start;
            input.useRadii=false;
            b2SimplexCache cache{};
            b2DistanceOutput distance;
            b2Distance(&distance,&cache,&input);
            if(distance.distance<=cast.proxyA.m_radius+probe.m_radius) {
                if(reg[8]&16) return true;
                separation=distance.distance-cast.proxyA.m_radius-probe.m_radius;
                n=distance.pointB-distance.pointA;
                if(n.Normalize()==0) {
                    n=p-fixture->GetBody()->GetWorldCenter();
                    n.Normalize();
                }
                p=distance.pointA+cast.proxyA.m_radius*n;
            } else {
                b2ShapeCastOutput out;
                if(!delta.LengthSquared() || !b2ShapeCast(&out,&cast)) return true;
                p=out.point; n=out.normal; fraction=out.lambda;
            }
        }
        record({id,shape2(fixture),-1,{p.x,p.y,0},{n.x,n.y,0},fraction,separation});
        return true;
    }
    void run(int kind) {
        start.Set(xy(),f(15));
        delta=xy(3)-xy();
        point=kind<=0;
        const float x=f(10),y=f(11),margin=f(16);
        const b2Vec2 points[]={{-x,-y},{x,-y},{x,y},{-x,y}};
        const b2Vec2 capsule[]={{0,-y*0.5f},{0,y*0.5f}};
        const b2Vec2 origin(0,0);
        if(kind==1) probe.Set(points,4,margin);
        if(kind==2) probe.Set(&origin,1,x+margin);
        if(kind==3) probe.Set(capsule,2,x+margin);
        if(kind==5) probe.Set(queryPoints,pointCount,margin);
        if(kind!=-1 || (reg[8]&4)) {
            const float radius=point?0:x+y+margin;
            const b2Vec2 pad(radius,radius);
            b2AABB bounds;
            bounds.lowerBound=b2Min(xy(),xy(3))-pad;
            bounds.upperBound=b2Max(xy(),xy(3))+pad;
            if(kind==6) {
                // In GodotPhysics2D a concave probe tests segment pairs at the
                // initial pose. Only convex probes sweep along the motion.
                delta.SetZero();
                for(int i=0;i<pointCount && numResults<resultLimit;i+=2) {
                    probe.Set(queryPoints+i,2,margin);
                    auto a=b2Mul(start,queryPoints[i]),b=b2Mul(start,queryPoints[i+1]);
                    b2Vec2 skin(margin,margin);
                    bounds.lowerBound=b2Min(a,b)-skin;
                    bounds.upperBound=b2Max(a,b)+skin;
                    w2->QueryAABB(this,bounds);
                }
            } else w2->QueryAABB(this,bounds);
        }
        if(kind==-1 && !numResults && delta.LengthSquared()) w2->RayCast(this,xy(),xy(3));
    }
};
#endif

#ifdef C3D_BULLET
static btConvexHullShape* queryHull;
static int hullCount;
static int childIndex(const btCollisionObject* obj,int i) {
    auto* shape=obj->getCollisionShape();
    if(shape->isCompound()) {
        auto* compound=static_cast<const btCompoundShape*>(shape);
        if(i<0 || i>=compound->getNumChildShapes()) i=0;
        if(!compound->getNumChildShapes()) return 0;
        shape=compound->getChildShape(i);
    }
    return shape->getUserIndex();
}
static void record3(const btCollisionObject* obj,int child,int face,
                    const btVector3& p,const btVector3& n,float fraction,float separation=0) {
    record({obj->getUserIndex(),childIndex(obj,child),face,
        {p.x(),p.y(),p.z()},{n.x(),n.y(),n.z()},fraction,separation});
}
static bool filter3D(btBroadphaseProxy* proxy) {
    return accepts(static_cast<btCollisionObject*>(proxy->m_clientObject)->getUserIndex());
}
struct Overlap3 final : btCollisionWorld::ContactResultCallback {
    btCollisionObject probe;
    // A cast can start inside one child and hit another child of the same
    // body. Only allocate for initial overlaps with compounds in GodotPhysics.
    btAlignedObjectArray<const btCollisionShape*> initial;
    bool point;
    bool needsCollision(btBroadphaseProxy* proxy) const override { return filter3D(proxy); }
    btScalar addSingleResult(btManifoldPoint& cp,const btCollisionObjectWrapper* a,int,int ia,
                             const btCollisionObjectWrapper* b,int,int ib) override {
        if(cp.getDistance()>0) return 0;
        const bool first=a->getCollisionObject()==&probe;
        auto* obj=(first?b:a)->getCollisionObject();
        // The wrapper's parent identifies a mesh in a compound. ia/ib
        // can be the triangle index rather than the shape index.
        auto* other=first?b:a;
        int child=first?ib:ia;
        if(other->m_parent && other->m_parent->getCollisionShape()->isConcave())
            child=other->m_parent->m_index;
        if(reg[8]&16) {
            const auto* shape=obj->getCollisionShape();
            if(!(reg[8]&32) && shape->isCompound()) {
                auto* parts=static_cast<const btCompoundShape*>(shape);
                if(unsigned(child)<unsigned(parts->getNumChildShapes())) {
                    auto* part=parts->getChildShape(child);
                    if(initial.findLinearSearch(part)==initial.size()) initial.push_back(part);
                }
            } else {
                int id=obj->getUserIndex();
                exclusions[id>>5]|=1u<<(id&31);
            }
            return 0;
        }
        record3(obj,child,-1,point?xyz():(first?cp.getPositionWorldOnB():cp.getPositionWorldOnA()),
                point?btVector3(0,0,0):(first?cp.m_normalWorldOnB:-cp.m_normalWorldOnB),0,cp.getDistance());
        return 0;
    }
};
struct Cast3 final : btCollisionWorld::ConvexResultCallback {
    const Overlap3& overlap;
    explicit Cast3(const Overlap3& cb):overlap(cb) {}
    bool needsCollision(btBroadphaseProxy* proxy) const override { return filter3D(proxy); }
    btScalar addSingleResult(btCollisionWorld::LocalConvexResult& r,bool world) override {
        auto* obj=r.m_hitCollisionObject;
        auto* info=r.m_localShapeInfo;
        int child=!info?0:info->m_shapePart>=0?info->m_shapePart:info->m_triangleIndex;
        const auto* shape=obj->getCollisionShape();
        auto basis=obj->getWorldTransform().getBasis();
        if(shape->isCompound()) {
            auto* parts=static_cast<const btCompoundShape*>(shape);
            if(unsigned(child)>=unsigned(parts->getNumChildShapes())) return 1;
            shape=parts->getChildShape(child);
            if(overlap.initial.findLinearSearch(shape)<overlap.initial.size()) return 1;
            basis*=parts->getChildTransform(child).getBasis();
        }
#ifdef C3D_INDEXED_MESH
        if((reg[8]&32) && shape->getShapeType()==FAST_CONCAVE_MESH_PROXYTYPE &&
                !(shape->getUserIndex2()&3) && info && info->m_shapePart>=0) {
            btVector3 v[3];
            if(!static_cast<const IndexedMesh*>(shape)->triangle(info->m_triangleIndex,v)) return 1;
            if((basis*((v[1]-v[0]).cross(v[2]-v[0]))).dot(xyz(3)-xyz())<=0) return 1;
        }
#endif
        if((reg[8]&32) && shape->getShapeType()==TRIANGLE_MESH_SHAPE_PROXYTYPE &&
                !(shape->getUserIndex2()&3) && info && info->m_shapePart>=0) {
            // C3D uses btTriangleMesh with 32-bit indices and btVector3 vertices.
            // The reported hit normal already faces the sweep, so recover the
            // original winding to reject back faces of single-sided Jolt meshes.
            auto* mesh=static_cast<const btBvhTriangleMeshShape*>(shape)->getMeshInterface();
            auto& part=static_cast<const btTriangleMesh*>(mesh)->getIndexedMeshArray()[0];
            int face=info->m_triangleIndex;
            if(unsigned(face)>=unsigned(part.m_numTriangles)) return 1;
            auto* idx=reinterpret_cast<const int*>(part.m_triangleIndexBase+face*part.m_triangleIndexStride);
            auto* v=reinterpret_cast<const btVector3*>(part.m_vertexBase);
            if((basis*((v[idx[1]]-v[idx[0]]).cross(v[idx[2]]-v[idx[0]]))).dot(xyz(3)-xyz())<=0) return 1;
        }
        record3(obj,child,-1,r.m_hitPointLocal,world?r.m_hitNormalLocal:
                obj->getWorldTransform().getBasis()*r.m_hitNormalLocal,r.m_hitFraction);
        return 1;
    }
};
struct Ray3 final : btCollisionWorld::RayResultCallback {
    // Boolean sensors can stop at the first accepted face. A direct-space
    // query or a RayCast3D with result getters must find the closest one.
    struct Witness { int body, child; };
    Witness* witness = nullptr;
    bool needsCollision(btBroadphaseProxy* proxy) const override { return filter3D(proxy); }
    btScalar addSingleResult(btCollisionWorld::LocalRayResult& r,bool world) override {
        auto* obj=r.m_collisionObject;
        auto* info=r.m_localShapeInfo;
        int face=info && info->m_shapePart>=0?info->m_triangleIndex:-1;
        int child=!info?0:face>=0?info->m_shapePart:info->m_triangleIndex;
        auto normal=world?r.m_hitNormalLocal:obj->getWorldTransform().getBasis()*r.m_hitNormalLocal;
        if(face>=0) {
            const auto* shape=obj->getCollisionShape();
            if(shape->isCompound()) {
                auto* parts=static_cast<const btCompoundShape*>(shape);
                if(unsigned(child)>=unsigned(parts->getNumChildShapes())) return m_closestHitFraction;
                shape=parts->getChildShape(child);
            }
            // Godot concave faces use clockwise winding. Height maps are
            // generated in Bullet winding. Jolt's fallback height-map
            // mesh reports user data 0 when face indices are enabled.
            unsigned metadata=shape->getUserIndex2();
            int mode=metadata&3;
            if(mode>=2) face=mode==3?0:-1;
            else { normal=-normal; face+=metadata>>2; }
            if(normal.dot(xyz(3)-xyz())>0) {
                if(!(reg[8]&8) || mode==0) return m_closestHitFraction;
                normal=-normal;
            }
        }
        if (witness) {
            *witness = {obj->getUserIndex() + 1, child};
            return m_closestHitFraction = 0;
        }
        record3(obj,child,face,xyz().lerp(xyz(3),r.m_hitFraction),normal,r.m_hitFraction);
        return m_closestHitFraction=r.m_hitFraction;
    }
};
static void probe3(btConvexShape& shape,bool point) {
    Overlap3 cb;
    cb.point=point;
    btTransform start;
    start.setIdentity(); start.setOrigin(xyz());
    if(!point) { btQuaternion q; q.setEuler(f(14),f(13),f(15)); start.setRotation(q); }
    cb.probe.setWorldTransform(start); cb.probe.setCollisionShape(&shape);
    w3->contactTest(&cb.probe,cb);
    if(!point && !numResults && xyz()!=xyz(3)) {
        Cast3 cast(cb);
        btTransform end=start; end.setOrigin(xyz(3));
        w3->convexSweepTest(&shape,start,end,cast);
    }
}
static void query3(int kind) {
    const float margin=f(16);
    if(kind==0 || (kind==-1 && (reg[8]&4))) {
        btSphereShape point(0.00001f);
        probe3(point,true);
    }
    if(kind==-1 && !numResults && xyz()!=xyz(3)) {
        Ray3 ray;
        ray.m_flags|=btTriangleRaycastCallback::kF_KeepUnflippedNormal;
        w3->rayTest(xyz(),xyz(3),ray);
    } else if(kind==1) {
        btBoxShape box(xyz(10)+btVector3(margin,margin,margin)); probe3(box,false);
    } else if(kind==2) {
        btSphereShape sphere(f(10)+margin); probe3(sphere,false);
    } else if(kind==3) {
        btCapsuleShape capsule(f(10)+margin,f(11)); probe3(capsule,false);
    } else if(kind==4) {
        btCylinderShape cylinder({f(10)+margin,f(11)+margin,f(10)+margin}); probe3(cylinder,false);
    } else if(kind==5 && queryHull && queryHull->getNumPoints()==hullCount) {
        queryHull->setMargin(margin);
        queryHull->recalcLocalAabb();
        probe3(*queryHull,false);
    }
}
#endif

static void clearQueryShape() {
#ifdef C3D_BOX
    delete[] queryPoints;
    queryPoints=nullptr;pointCount=pointCapacity=0;
#endif
#ifdef C3D_BULLET
    delete queryHull;
    queryHull=nullptr;hullCount=0;
#endif
}
// The prepare/append operations use the dimension, not a body slot.
// Points are read synchronously and discarded after the query or world reset.
static bool queryShape(int dim,int count,bool start) {
    if(start) clearQueryShape();
#ifdef C3D_BOX
    if(dim==2) {
        if(start && count>=2 && count<=4096) {
            queryPoints=new b2Vec2[count];pointCapacity=count;
        } else if(!start && pointCount<pointCapacity) queryPoints[pointCount++]=xy(20);
        else return false;
        return true;
    }
#endif
#ifdef C3D_BULLET
    if(dim==3) {
        if(start && count>=4 && count<=4096) {
            queryHull=new btConvexHullShape;hullCount=count;
        } else if(!start && queryHull && queryHull->getNumPoints()<hullCount)
            queryHull->addPoint(xyz(20),false);
        else return false;
        return true;
    }
#endif
    return false;
}

static int query(int dim,int kind,int limit) {
    numResults=0;
    resultLimit=limit>64?64:limit;
    if(resultLimit>0 && (kind<=0 || (f(10)>0 && f(16)>=0))) {
#ifdef C3D_BOX
        if(dim==2 && w2) {
            Query2 cb;
            bool ready=queryPoints && pointCount==pointCapacity;
            if(kind<=3 || (kind==5 && ready && pointCount<=255)) cb.run(kind);
            if(kind==6 && ready && pointCount%2==0 && !(reg[8]&16)) cb.run(kind);
        }
#endif
#ifdef C3D_BULLET
        if(dim==3 && w3 && kind<=5) query3(kind);
#endif
    }
    if(kind==5 || kind==6) clearQueryShape();
    for(auto& bits:exclusions) bits=0;
    return numResults;
}

#ifdef C3D_BOX
// Compare two Shape2D resources directly. No temporary bodies, fixture IDs or
// world mutations. Each half of the register bank describes one convex part.
struct ShapePairPart {
    b2Vec2 points[8],motion;
    b2DistanceProxy proxy;
    b2Transform pose;
    bool read(int base) {
        int n=reg[base];
        if(n<1 || n>8) return false;
        for(int i=0;i<n;i++) points[i]=xy(base+1+i*2);
        proxy.Set(points,n,f(base+17));
        motion=xy(base+18);
        pose.SetIdentity();
        return true;
    }
};
static int compareShapes() {
    ShapePairPart a,b;
    if(!a.read(0) || !b.read(24)) return 0;
    b2DistanceInput in;
    in.proxyA=a.proxy;in.proxyB=b.proxy;in.transformA=a.pose;in.transformB=b.pose;in.useRadii=false;
    b2DistanceOutput out;
    b2SimplexCache cache{};
    b2Distance(&out,&cache,&in);
    auto p=out.pointA,q=out.pointB;
    if(out.distance<=a.proxy.m_radius+b.proxy.m_radius) {
        auto n=q-p;
        if(n.Normalize()==0) {
            // GJK returns overlapping witnesses inside a polygon. Project
            // onto the minimum separating axis to recover the two faces.
            float best=1e30f;
            auto project=[&](b2Vec2 axis) {
                if(axis.Normalize()==0) return;
                float hi=-1e30f,lo=1e30f;
                for(int i=0;i<a.proxy.m_count;i++) hi=b2Max(hi,b2Dot(axis,a.points[i]));
                for(int i=0;i<b.proxy.m_count;i++) lo=b2Min(lo,b2Dot(axis,b.points[i]));
                if(hi-lo>=best) return;
                best=hi-lo;n=axis;
                p=out.pointA+(hi-b2Dot(axis,out.pointA))*axis;
                q=out.pointB+(lo-b2Dot(axis,out.pointB))*axis;
            };
            for(int side=0;side<2;side++) {
                auto& part=side?b:a;
                for(int i=0;i<part.proxy.m_count;i++) {
                    auto edge=part.points[(i+1)%part.proxy.m_count]-part.points[i];
                    project({edge.y,-edge.x});project({-edge.y,edge.x});
                }
            }
            if(best==1e30f) n.Set(1,0);
        }
        p+=a.proxy.m_radius*n;q-=b.proxy.m_radius*n;
    } else {
        b2ShapeCastInput cast;
        cast.proxyA=a.proxy;cast.proxyB=b.proxy;cast.transformA=a.pose;cast.transformB=b.pose;
        cast.translationB=b.motion-a.motion;
        b2ShapeCastOutput result;
        if(!cast.translationB.LengthSquared() || !b2ShapeCast(&result,&cast)) return 0;
        p=q=result.point+result.lambda*a.motion;
    }
    hit[0]=p.x;hit[1]=p.y;hit[2]=q.x;hit[3]=q.y;
    return 1;
}
#endif
