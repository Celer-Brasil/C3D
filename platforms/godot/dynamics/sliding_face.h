#pragma once

#if defined(C3D_CLRN) && defined(__GNUC__)
#pragma GCC push_options
// Do not contract the dot products that select the deepest corner.
#pragma GCC optimize ("Os","fp-contract=off")
#endif

// Keep one manifold per supporting body. When a box slides off a
// support, reuse the storage once the previous step can no longer match.
template<class Face>
struct FaceCache {
    unsigned tick=0;
    int support=-1;
    Face* next=nullptr;
    static Face* find(const btBoxShape& shape,int id,unsigned frame) {
        auto* head=static_cast<Face*>(shape.getUserPointer());
        Face* spare=nullptr;
        for(auto* p=head;p;p=p->next) {
            if(p->support==id)return p;
            if(frame-p->tick>1)spare=p;
        }
        if(spare)return spare;
        auto* result=new Face;
        result->next=head;
        const_cast<btBoxShape&>(shape).setUserPointer(result);
        return result;
    }
    static void release(void* head) {
        auto* p=static_cast<Face*>(head);
        while(p){auto* next=p->next;delete p;p=next;}
    }
};

// GodotPhysics3D keeps contacts for one additional tick until the local
// witnesses separate. A sliding face can therefore load the same edge twice.
// Keep these witnesses on the moving shape, independently of Bullet's
// reduction of its four-point manifold. Distances are in metres.
struct SlidingFace : FaceCache<SlidingFace> {
    BT_DECLARE_ALIGNED_ALLOCATOR();
    using V=btVector3;
    using M=btMatrix3x3;
    bool movingSupport=false, inStack=false;
    signed char lowerFirst=-1;
    // Godot checks boxes that left their expanded AABB before a newly
    // inserted support. In a falling column this changes the island walk.
    bool moved=false,upperFirst=false;
    float margin=-1;
    float low[3]={},high[3]={};
    bool overlaps(const SlidingFace& other) const {
        if(margin<0 || other.margin<0)return false;
        for(int i=0;i<3;i++)if(low[i]>other.high[i] || high[i]<other.low[i])return false;
        return true;
    }
    void follow(const btTransform& pose,const V& size,int pairs) {
        const V extent=pose.getBasis().absolute()*size;
        const V& center=pose.getOrigin();
        // Shape growth uses 5% of the previous horizontal/vertical
        // half-size sum. The BVH then pads the leaf separately.
        if(margin<0)margin=.05f*(size.x()+size.y());
        const V half=extent+V(margin,margin,margin);
        V lo=center-half,hi=center+half;
        margin=.05f*(half.x()+half.y());
        float shrink=0;
        moved=false;
        for(int i=0;i<3;i++) {
            if(lo[i]<low[i] || hi[i]>high[i])moved=true;
            shrink+=(high[i]-low[i])-2*half[i];
        }
        // Shrink a loose leaf past 110% of the six 0.1 m margins.
        moved|=shrink>=6*.1f*1.1f;
        if(moved) {
            // One active neighbour consumes one ninth of the padding.
            const float pad=.1f*(1-pairs/9.f);
            for(int i=0;i<3;i++){low[i]=lo[i]-pad;high[i]=hi[i]+pad;}
        }
    }
    struct Point {
        // On a moving support both witnesses must follow their own basis.
        // On a fixed one floor is already relative to its origin in world axes.
        V floor,local,normal,friction;
        float load,biasLoad,centerLoad;
        bool fresh;
    } pt[4];
    int count=0;
    static V unit(V v,bool precise) {
        if(!precise)return v.normalized();
        float s=v.length();
        return V(v.x()/s,v.y()/s,v.z()/s);
    }
    // An oblique impact can load just one corner. Use the separating axis
    // with the least overlap to distinguish a vertex from a supporting edge.
    static V supportAxis(const V& center,const M& rot,const V& size,const M& surface,const V& bounds) {
        V best=surface.getColumn(1);
        float minimum=BT_LARGE_FLOAT;
        auto consider=[&](V n) {
            if(n.dot(center)<0)n=-n;
            // Subtract the interval endpoints in this order. Reassociating
            // the two radii changes ties between edge and vertex axes.
            float overlap=(surface.transpose()*n).absolute().dot(bounds)
                         - (center.dot(n)-(rot.transpose()*n).absolute().dot(size));
            if(overlap<minimum){minimum=overlap;best=n;}
        };
        for(int i=0;i<3;i++)consider(unit(surface.getColumn(i),true));
        for(int i=0;i<3;i++)consider(unit(rot.getColumn(i),true));
        for(int i=0;i<3;i++)for(int j=0;j<3;j++){
            V n=surface.getColumn(i).cross(rot.getColumn(j));
            if(n.length2()>1e-5f)consider(unit(n,true));
        }
        return best;
    }
    static int feature(V* points,V normal,const V& origin,const M& basis,const V& extent){
        V d=unit(basis.transpose()*normal,true);
        for(int k=0;k<3;k++)if(btFabs(d[k])>.9998f){
            int u=(k+1)%3,v=(k+2)%3;
            for(int j=0;j<4;j++) {
                V corner=extent;
                if(d[k]<0)corner[k]=-extent[k];
                if((j==0 || j==3)==(d[k]>0))corner[u]=-extent[u];
                if(j>=2)corner[v]=-extent[v];
                points[j]=origin+basis*corner;
            }
            return 4;
        }
        V p(d.x()<0?-extent.x():extent.x(),d.y()<0?-extent.y():extent.y(),d.z()<0?-extent.z():extent.z());
        for(int k=0;k<3;k++)if(btFabs(d[k])<.0002f){
            p[k]=extent[k];points[0]=origin+basis*p;
            p[k]=-extent[k];points[1]=origin+basis*p;
            return 2;
        }
        points[0]=origin+basis*p;
        return 1;
    }
    // Discard stale points, recycle nearby witnesses, then keep the four
    // deepest contacts. The order matters for the sequential impulses.
    void refresh(V center,M rotation,V size,V bounds,const M& surface,bool moving=false,bool stack=false) {
        inStack=stack;
        // For a planar incline, do not let a sub-Q16 tilt across the
        // slope choose a transverse rocking axis when witnesses tie.
        V axis=surface.getColumn(1);
        V projected=rotation.transpose()*axis;
        int along=btFabs(surface[1][0])>btFabs(surface[1][2])?0:2;
        bool planar=!stack && btFabs(surface[1][along])>.0001f && btFabs(surface[1][2-along])<1e-6f &&
                    btFabs(rotation.getColumn(along).dot(surface.getColumn(along)))>.9998f &&
                    btFabs(projected[2-along])*size[2-along]<.5f/65536;
        auto depth=[&](const Point& p){
            if(planar) return -projected[along]*p.local[along];
            return ((moving?surface*p.floor:p.floor)-(rotation*p.local+center)).dot(p.normal);
        };
        for(int i=0;i<count;){
            auto& p=pt[i];
            V d=(moving?surface*p.floor:p.floor)-(rotation*p.local+center);
            if(!p.fresh || d.dot(p.normal)<-0.05f || (d-p.normal*d.dot(p.normal)).length2()>.05f*.05f) {
                pt[i]=pt[--count]; continue;
            }
            p.fresh=false;
            i++;
        }
        // Clip the supporting face in the four side planes of the moving box.
        // This also gives a stable winding when a box spins around its Y axis.
        V corners[4],vertices[2][8];
        for(int i=0;i<4;i++) {
            float x=i<2?1:-1,z=i==0||i==3?-1:1;
            corners[i]=center+rotation*V(x*size.x(),-size.y(),-z*size.z());
            vertices[0][i]=surface*V(x*bounds.x(),bounds.y(),z*bounds.z());
        }
        int n=4,top=4;
        if(stack && (projected.y()<.9998f || (moving && center.y()<size.y()+bounds.y()-.1f))) {
            axis=supportAxis(center,rotation,size,surface,bounds);
            n=feature(vertices[0],axis,V(0,0,0),surface,bounds);
            top=feature(corners,-axis,center,rotation,size);
        }
        // Clip the smaller feature against the larger one, then restore
        // ownership of both witnesses before looking up their impulses.
        const bool flip=top<n;
        if(flip) {
            for(int i=0;i<4;i++)btSwap(corners[i],vertices[0][i]);
            btSwap(n,top);
            axis=-axis;
        }
        V up=axis;
        if(top==4) {
            up=unit((corners[2]-corners[0]).cross(corners[1]-corners[0]),stack);
            if(up.dot(axis)<0)up=-up;
            const V origin=flip?V(0,0,0):center;
            const int planes=n==1?0:4;
            for(int edge=0;edge<planes && n;edge++) {
                const V& a=corners[edge];
                V normal=unit((corners[(edge+1)%4]-a).cross(up),stack);
                if((origin-a).dot(normal)>0)normal=-normal;
                float plane=normal.dot(a);
                auto* in=vertices[edge&1];
                auto* out=vertices[1-(edge&1)];
                int next=0;
                for(int i=0;i<n;i++) {
                    V from=in[i],to=in[(i+1)%n];
                    float da=normal.dot(from)-plane,db=normal.dot(to)-plane;
                    if(da<=0 && next<8)out[next++]=from;
                    // A segment has only one crossing, even when traversed
                    // in both directions by the polygon loop.
                    if(da*db<0 && next<8 && (n!=2 || !i))
                        out[next++]=from+(to-from)*(-da/normal.dot(to-from));
                }
                n=next;
            }
        } else if(n==2) {
            V a=vertices[0][1]-vertices[0][0],b=corners[1]-corners[0];
            V c=a.cross(b).cross(b);
            float den=a.dot(c);
            if(btFabs(den)>1e-5f) {
                float t=(c.dot(corners[0])-vertices[0][0].dot(c))/den;
                vertices[0][0]+=a*btClamped(t,0.f,1.f);
                n=1;
            } else {
                // Parallel edges share the overlap of their intervals.
                float length=a.length();
                if(length<=1e-6f)return;
                V dir=a/length;
                V start=vertices[0][0];
                float t0=(corners[0]-start).dot(dir),t1=(corners[1]-start).dot(dir);
                if(t0>t1)btSwap(t0,t1);
                if(t0>length || t1<0)return;
                vertices[0][0]=start+dir*btMax(0.f,t0);
                vertices[0][1]=start+dir*btMin(length,t1);
            }
        }
        for(int i=0;i<n;i++) {
            V f=vertices[0][i],x=corners[0];
            if(top==4)x=f-up*(up.dot(f)-up.dot(x));
            else if(top==2){
                V dir=corners[1]-x;
                if(dir.length2()>1e-12f)x+=dir*((f-x).dot(dir)/dir.length2());
            }
            if((f-x).dot(axis)<=0)continue;
            if(flip)btSwap(f,x);
            V local=rotation.transpose()*(x-center);
            Point next={moving?surface.transpose()*f:f,local,unit(f-x,stack),V(0,0,0),0,0,0,true};
            float h=depth(next);
            int slot=-1;
            float min=h;
            for(int j=0;j<count;j++){
                auto& p=pt[j];
                if((p.floor-next.floor).length2()<.0001f && (p.local-local).length2()<.0001f) {
                    next.load=p.load;
                    next.friction=p.friction;
                    next.biasLoad=p.biasLoad;
                    next.centerLoad=p.centerLoad;
                    slot=j;
                    break;
                }
                if(count==4 && depth(p)<min){min=depth(p);slot=j;}
            }
            if(count<4 && slot<0)slot=count++;
            if(slot>=0)pt[slot]=next;
        }
    }
    // Accumulate a vector friction impulse after each normal impulse.
    // Penetration correction is separate from the observable velocities.
    struct Motion {
        float inv;
        const M& inertia;
        V &v,&w,&bv,&bw;
        V angular(V r,V n) const {return (inertia*r.cross(n)).cross(r);}
        void apply(V r,V push,bool bias=false,float limit=0) const {
            if(!inv)return;
            (bias?bv:v)+=inv*push;
            V delta=inertia*r.cross(push);
            // Godot bounds each split angular impulse, preserving its direction.
            if(limit && delta.length2()>limit*limit)delta=unit(delta,true)*limit;
            (bias?bw:w)+=delta;
        }
    };
    struct Row { V a,b;float mass,target;bool on; };
    float maxBiasSpin;
    void prepare(Row* rows,const Motion& top,const Motion& base,V center,
                 const M& rot,const M& surface,float dt,bool stack=false) {
        maxBiasSpin=(SIMD_PI/8)/dt;
        for(int i=0;i<count;i++) {
            auto& p=pt[i];auto& r=rows[i];
            V q=rot*p.local+center;
            r.a=stack?q-center:rot*p.local;
            r.b=base.inv?surface*p.floor:p.floor;
            float depth=(r.b-q).dot(p.normal);
            r.on=depth>0;
            if(!r.on)continue;
            // Inverse dt is rounded before multiplying the bias in Godot.
            r.target=btMax(depth-.01f,0.f)*(.8f*(1.f/dt));
            V n=p.normal;
            r.mass=1/((top.inv+base.inv)+(n.dot(base.angular(r.b,n))+n.dot(top.angular(r.a,n))));
            V push=n*p.load+p.friction;
            top.apply(r.a,push);
            base.apply(r.b,-push);
        }
    }
    void solve(Row* rows,const Motion& top,const Motion& base,float mu,bool stack=false) {
        for(int i=0;i<count;i++){
            auto& p=pt[i];auto& r=rows[i];
            if(!r.on)continue;
            r.on=false;
            V n=p.normal;
            auto error=[&](){
                return r.target-(top.bv+top.bw.cross(r.a)-base.bv-base.bw.cross(r.b)).dot(n);
            };
            float delta=error();
            if(btFabs(delta)>.0001f){
                float prev=p.biasLoad;
                p.biasLoad=btMax(0.f,prev+delta*r.mass);
                V push=n*(p.biasLoad-prev);
                top.apply(r.a,push,true,maxBiasSpin);
                base.apply(r.b,-push,true,maxBiasSpin);
                delta=error();
                if(btFabs(delta)>.0001f){
                    float old=stack?p.centerLoad:0;
                    p.centerLoad=btMax(0.f,old+delta/(top.inv+base.inv));
                    V correction=n*(p.centerLoad-old);
                    top.bv+=correction*top.inv;
                    base.bv-=correction*base.inv;
                }
                r.on=true;
            }
            float vn=(top.v+top.w.cross(r.a)-base.v-base.w.cross(r.b)).dot(n);
            if(btFabs(vn)>.0001f) {
                float prev=p.load;
                p.load=btMax(0.f,prev-vn*r.mass);
                V push=n*(p.load-prev);
                top.apply(r.a,push);
                base.apply(r.b,-push);
                r.on=true;
            }
            V u=(top.v+top.w.cross(r.a))-(base.v+base.w.cross(r.b));
            u-=n*n.dot(u);
            float speed=u.length();
            if(speed>.0001f) {
                if(stack) u=V(u.x()/speed,u.y()/speed,u.z()/speed);
                else u/=speed;
                V prev=p.friction;
                u*= -speed/(top.inv+base.inv+u.dot(base.angular(r.b,u)+top.angular(r.a,u)));
                p.friction+=u;
                float len=p.friction.length();
                if(len>1e-5f && len>p.load*mu)p.friction*=p.load*mu/len;
                V push=p.friction-prev;
                top.apply(r.a,push);
                base.apply(r.b,-push);
                r.on=true;
            }
        }
    }
    // Expose the same witnesses and impulses to direct-state queries that
    // drove the solution, including points retained from the previous tick.
    void publish(btPersistentManifold& manifold,bool movingFirst,const btTransform& pose,
                 const btTransform& base) const {
        if(!count){manifold.clearManifold();return;}
        auto source=manifold.getContactPoint(0);
        manifold.setNumContacts(count);
        for(int i=0;i<count;i++) {
            const auto& p=pt[i];
            auto& cp=manifold.getContactPoint(i);
            cp=source;
            V q=pose*p.local;
            V local=movingSupport?p.floor:base.getBasis().transpose()*p.floor;
            V floor=movingSupport?base*local:base.getOrigin()+p.floor;
            cp.m_localPointA=movingFirst?p.local:local;
            cp.m_localPointB=movingFirst?local:p.local;
            cp.m_positionWorldOnA=movingFirst?q:floor;
            cp.m_positionWorldOnB=movingFirst?floor:q;
            cp.m_normalWorldOnB=movingFirst?p.normal:-p.normal;
            cp.setDistance((q-floor).dot(p.normal));
            cp.m_appliedImpulse=p.load;
            cp.m_appliedImpulseLateral1=p.friction.length();
            cp.m_appliedImpulseLateral2=0;
            if(cp.m_appliedImpulseLateral1>0)
                cp.m_lateralFrictionDir1=(movingFirst?p.friction:-p.friction)/cp.m_appliedImpulseLateral1;
        }
    }

    // For a level face Jolt combines tangential forces at the centre of
    // pressure. Its two effective masses differ for a rectangular footprint.
    // The normal load also limits torsion by the contact radius.
    static bool level(btSolverBody& body,btPersistentManifold& m,V half,float mu,
                      const btContactSolverInfo& info) {
        auto& rb=*body.m_originalBody;
        V v=body.m_linearVelocity+body.m_externalForceImpulse;
        V spin=body.m_angularVelocity+body.m_externalTorqueImpulse;
        if(half.x()==half.z() && btFabs(spin.y())<1e-5f) return false;
        if(info.m_numIterations<2 || m.getNumContacts()!=4 || v.y()>=0 || btFabs(spin.x())+btFabs(spin.z())>.0001f ||
           body.m_worldTransform.getBasis()[1][1]<.999999f) return false;
        // Leave tipping and impacts to the full solver.
        if(half.y()*mu>=btMin(half.x(),half.z()) || btFabs(body.m_linearVelocity.y())>.001f)
            return false;
        const auto& inertia=rb.getInvInertiaTensorWorld();
        float inv=rb.getInvMass(),h2=half.y()*half.y();
        float mx=1/(inv+h2*inertia[2][2]),mz=1/(inv+h2*inertia[0][0]);
        float load=-v.y()/inv,limit=mu*load;
        float x=0,z=0;
        for(int i=1;i<info.m_numIterations;i++) {
            x-=mx*(v.x()+x*inv);
            z-=mz*(v.z()+z*inv);
            float len2=x*x+z*z;
            if(len2>limit*limit) {
                float s=limit/btSqrt(len2);
                x*=s; z*=s;
            }
        }
        V friction(x,0,z);
        float radius=btSqrt(half.x()*half.x()+half.z()*half.z());
        float torque=limit*radius;
        float twist=btClamped(-spin.y()/inertia[1][1],-torque,torque);
        body.m_linearVelocity=V(v.x()+x*inv,0,v.z()+z*inv);
        body.m_angularVelocity=V(0,spin.y()+twist*inertia[1][1],0);
        body.m_externalForceImpulse.setZero();
        body.m_externalTorqueImpulse.setZero();
        bool first=m.getBody0()==&rb;
        for(int i=0;i<4;i++) {
            auto& cp=m.getContactPoint(i);
            V r=(first?cp.getPositionWorldOnA():cp.getPositionWorldOnB())-body.m_worldTransform.getOrigin();
            V shear=friction+V(r.z(),0,-r.x())*(twist/(radius*radius));
            cp.m_appliedImpulse=load*.25f;
            cp.m_lateralFrictionDir1=first?shear:-shear;
            cp.m_appliedImpulseLateral1=.25f;
            cp.m_appliedImpulseLateral2=0;
        }
        return true;
    }

    static SlidingFace* acquire(const btBoxShape& shape,const btRigidBody& base,unsigned tick) {
        int id=base.getUserIndex2();
        auto* head=static_cast<SlidingFace*>(shape.getUserPointer());
        auto* patch=(head && head->support<0 && head->tick+1==tick)?head:find(shape,id,tick);
        if(patch->tick+1!=tick || patch->support!=id) {
            patch->count=0;
            patch->upperFirst=patch->support<0 && patch->tick+1==tick && patch->moved;
            patch->lowerFirst=-1;
        }
        patch->support=id;
        patch->movingSupport=base.getInvMass()!=0;
        patch->tick=tick;
        return patch;
    }

    static bool slide(btSolverBody& body,const btRigidBody& base,btPersistentManifold& manifold,
                      const btContactSolverInfo& info,unsigned tick,bool jolt) {
        auto* box=body.m_originalBody;
        auto* shape=static_cast<btBoxShape*>(box->getCollisionShape());
        auto& pose=body.m_worldTransform;
        auto& frame=base.getWorldTransform();
        V size=shape->getHalfExtentsWithMargin();
        V bounds=static_cast<const btBoxShape*>(base.getCollisionShape())->getHalfExtentsWithMargin();
        V center=pose.getOrigin()-frame.getOrigin();
        const auto& rotation=pose.getBasis();
        const auto& first=manifold.getContactPoint(0);
        if(!info.m_splitImpulse || info.m_splitImpulseTurnErp<=0 || first.m_combinedRestitution || !first.m_combinedFriction ||
           !base.getLinearVelocity().fuzzyZero() || !base.getAngularVelocity().fuzzyZero() ||
           box->getCcdMotionThreshold() || box->getUserPointer() ||
           box->getAngularFactor()!=V(1,1,1) || box->getLinearFactor()!=V(1,1,1) ||
           !base.isStaticObject()) return false;
        // Work relative to the support. A clipped face can remain in contact
        // beyond the ledge while the centre of mass starts to fall.
        const auto& surface=frame.getBasis();
        auto rel=surface.transpose()*rotation;
        auto offset=surface.transpose()*center;
        V radius=rel.absolute()*size;
        float depth=bounds.y()+radius.y()-offset.y();
        bool inside=btFabs(offset.x())+radius.x()<bounds.x() &&
                    btFabs(offset.z())+radius.z()<bounds.z();
        if(offset.y()<=bounds.y() || rel[1][1]<(inside?.9998f:.94f) ||
           btFabs(first.m_normalWorldOnB.dot(surface.getColumn(1)))<.94f) return false;
        if(jolt && !inside) {
            // At the end of a ledge the normal joins the nearest points
            // on the two rounded cores, not the unbounded bottom plane.
            auto* floor=static_cast<const btBoxShape*>(base.getCollisionShape());
            V rim=floor->getHalfExtentsWithoutMargin();
            V local=offset;
            for(int i=0;i<3;i++) local[i]=btClamped(local[i],-rim[i],rim[i]);
            V delta=rotation.transpose()*(center-surface*local);
            V core=shape->getHalfExtentsWithoutMargin();
            for(int i=0;i<3;i++) delta[i]-=btClamped(delta[i],-core[i],core[i]);
            V normal=rotation*delta;
            float gap=normal.length()-floor->getMargin()-shape->getMargin();
            if(gap>0 && normal.dot(surface.getColumn(1))>0) {
                normal.normalize();
                // The nearest rim to the centre need not be the nearest
                // feature of a yawed box. Require a true separating axis.
                float reach=core.dot((rotation.transpose()*normal).absolute())+shape->getMargin()
                           +rim.dot((surface.transpose()*normal).absolute())+floor->getMargin();
                if(center.dot(normal)<=reach) return false;
                V v=body.m_linearVelocity+body.m_externalForceImpulse;
                V w=body.m_angularVelocity+body.m_externalTorqueImpulse;
                bool closing=false;
                for(int j=0;j<manifold.getNumContacts();j++) {
                    auto& cp=manifold.getContactPoint(j);
                    V r=(manifold.getBody0()==box?cp.getPositionWorldOnA():cp.getPositionWorldOnB())-pose.getOrigin();
                    if((v+w.cross(r)).dot(normal)<0) closing=true;
                }
                if(!closing) {manifold.clearManifold();return true;}
            }
        }
        if(jolt) return inside && surface==M::getIdentity() && depth>=-1e-5f && depth<=.05f &&
                         level(body,manifold,size,first.m_combinedFriction,info);
        if(depth<=0 || depth>=size.y()) return false;
        // Bullet may keep an old witness on the far side of the ledge.
        // Reject it if the bottom plane separates the entire support.
        if(!inside && center.dot(rotation.getColumn(1)) >=
                      size.y()+bounds.dot(rel.getColumn(1).absolute())-1e-6f) {
            manifold.clearManifold();
            return true;
        }

        auto* patch=acquire(*shape,base,tick);
        patch->refresh(center,rotation,size,bounds,surface);
        if(!patch->count) return false;
        auto v=body.m_linearVelocity+body.m_externalForceImpulse;
        auto w=body.m_angularVelocity+body.m_externalTorqueImpulse;
        V bv(0,0,0),bw(0,0,0);
        Row rows[4];
        V zero(0,0,0);
        M fixed; fixed.setZero();
        Motion top={box->getInvMass(),box->getInvInertiaTensorWorld(),v,w,bv,bw};
        Motion ground={0,fixed,zero,zero,zero,zero};
        patch->prepare(rows,top,ground,center,rotation,surface,info.m_timeStep);
        for(int k=0;k<info.m_numIterations;k++)patch->solve(rows,top,ground,first.m_combinedFriction);
        body.m_linearVelocity=v;
        body.m_angularVelocity=w;
        body.m_externalForceImpulse.setZero();
        body.m_externalTorqueImpulse.setZero();
        patch->publish(manifold,manifold.getBody0()==box,pose,frame);
        body.m_pushVelocity=bv;
        body.m_turnVelocity=bw/info.m_splitImpulseTurnErp;
        return true;
    }
};
#if defined(C3D_CLRN) && defined(__GNUC__)
#pragma GCC pop_options
#endif
