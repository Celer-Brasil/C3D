#pragma once

// Jolt solves one tangential constraint and one twist per contact patch,
// followed by the unilateral normal constraints at the individual points.
struct JoltFace : FaceCache<JoltFace> {
    BT_DECLARE_ALIGNED_ALLOCATOR();
    using V=btVector3;
    using Motion=SlidingFace::Motion;
    struct Point { V local,floor,a,b; float load,mass,bias,radius; } pt[4];
    V relative,axis,n,a,b,x,z;
    btQuaternion rotation;
    float mx,mz,mt,fx,fz,twist;
    static uint64_t key(const btRigidBody* a,const btRigidBody* b) {
        // A world reserves the first ID. Single shapes have no subshape bits.
        unsigned i=a->getUserIndex2(),j=b->getUserIndex2();
        if(i>j)btSwap(i,j);
        // Sort by Jolt's FNV-1a hash of the two body/subshape IDs.
        unsigned words[]={i,~0u,j,~0u};
        uint64_t h=0xcbf29ce484222325ULL;
        for(auto w:words)for(int k=0;k<4;k++,w>>=8)h=(h^(w&255))*0x100000001b3ULL;
        return h;
    }
    // Clip the incident face along the separation axis. The starting
    // vertex and winding determine the order of the normal impulses.
    bool refresh(const btTransform& pose,const btTransform& surface,V size,V bounds,
                 bool boxFirst,bool keep) {
        const auto& rot=pose.getBasis();
        const auto& floor=surface.getBasis();
        V d=pose.getOrigin()-surface.getOrigin();
        float best=-BT_LARGE_FLOAT;
        for(int i=0;i<4;i++) {
            V u=(i&1?rot:floor).getColumn(2).cross((i&2?rot:floor).getColumn(0));
            if(u.length2()<1e-8f)continue;
            u.normalize();
            float gap=u.dot(d)-size.dot((rot.transpose()*u).absolute())-bounds.dot((floor.transpose()*u).absolute());
            if(gap>best){best=gap;n=u;}
        }
        if(n.y()<.9998f || best>.02f)return false;
        axis=rot.transpose()*n;
        const auto& ref=boxFirst?rot:floor;
        const auto& inc=boxFirst?floor:rot;
        V h=boxFirst?size:bounds,g=boxFirst?bounds:size;
        V offset=boxFirst?-d:d;
        V poly[2][8],corners[4];
        auto face=[](int i,V r,bool up) {
            float x=i==1 || i==2?1:-1,z=i>=2?1:-1;
            if(up)btSwap(x,z);
            return V(x*r.x(),up?r.y():-r.y(),z*r.z());
        };
        for(int i=0;i<4;i++) {
            poly[0][i]=inc*face(i,g,boxFirst)+offset;
            corners[i]=ref*face(i,h,!boxFirst);
        }
        int count=4;
        for(int k=0;k<4;k++){
            V origin=corners[k],side=(boxFirst?-n:n).cross(corners[(k+1)%4]-origin);
            V* in=poly[k&1],*out=poly[1-(k&1)];
            int next=0;
            V last=in[count-1];
            float prev=(last-origin).dot(side);
            for(int i=0;i<count;i++) {
                V v=in[i];
                float dist=(v-origin).dot(side);
                if((dist>0)!=(prev>0) && next<8)
                    out[next++]=last+(v-last)*(prev/(prev-dist));
                if(dist>0 && next<8)out[next++]=v;
                last=v;prev=dist;
            }
            if(next<4)return false;
            count=next;
        }
        V up=ref.getColumn(1);
        // Preserve winding for a quad. For a larger polygon pick the
        // deepest distant diagonal and the two extremes on either side.
        float depth[8];
        int pick[]={0,1,2,3};
        for(int i=0;i<count;i++)
            depth[i]=(poly[0][i]-corners[0]).dot(up)/n.dot(up);
        if(count>4){
            auto farthest=[&](V from){
                float score=-1;
                int result=0;
                for(int i=0;i<count;i++){
                    V v=poly[0][i]-from;
                    float weight=(v-n*n.dot(v)).length2()*btMax(1e-6f,depth[i]*depth[i]);
                    if(weight>score){score=weight;result=i;}
                }
                return result;
            };
            pick[0]=farthest(V(0,0,0));
            V first=poly[0][pick[0]];
            pick[2]=farthest(first);
            V side=(poly[0][pick[2]]-first).cross(boxFirst?-n:n);
            float lo=0,hi=0;
            for(int i=0;i<count;i++){
                float t=side.dot(poly[0][i]-first);
                if(t<lo){lo=t;pick[1]=i;}
                if(t>hi){hi=t;pick[3]=i;}
            }
            if(lo>=0 || hi<=0)return false;
        }
        V local[4],below[4];
        float load[4]={};
        V base=boxFirst?pose.getOrigin():surface.getOrigin();
        auto inverseBox=pose.inverse(),inverseFloor=surface.inverse();
        for(int used=0;used<4;used++){
            int j=pick[used];
            V v=poly[0][j],q=v-n*depth[j];
            // Use the world witnesses directly on the first solve. A
            // round trip through the cache can shift a reversal by a tick.
            auto& point=pt[used];
            point.a=base+(boxFirst?q:v);
            point.b=base+(boxFirst?v:q);
            local[used]=inverseBox*point.a;
            below[used]=inverseFloor*point.b;
            if(keep)for(auto& p:pt)
                if((local[used]-p.local).length2()<.0001f && (below[used]-p.floor).length2()<.0001f){
                    load[used]=p.load;break;
                }
        }
        for(int i=0;i<4;i++){pt[i].load=load[i];pt[i].local=local[i];pt[i].floor=below[i];}
        return true;
    }
    bool prepare(const btRigidBody& box,const btRigidBody& floor,
                 const Motion& top,const Motion& base,float dt,unsigned frame) {
        auto& pose=box.getWorldTransform();
        auto& surface=floor.getWorldTransform();
        V offset=surface.invXform(pose.getOrigin());
        // Reuse local witnesses for small relative motion (1 mm, 2 degrees).
        auto turn=surface.getRotation().inverse()*pose.getRotation();
        bool keep=support==floor.getUserIndex2() && tick+1==frame;
        if(!keep)fx=fz=twist=0;
        bool fresh=!keep || (relative-offset).length2()>1e-6f || btFabs(turn.dot(rotation))<.9998477f;
        if(fresh) {
            rotation=turn;
            relative=offset;
            V size=static_cast<const btBoxShape*>(box.getCollisionShape())->getHalfExtentsWithMargin();
            V bounds=static_cast<const btBoxShape*>(floor.getCollisionShape())->getHalfExtentsWithMargin();
            // A moving pair uses the older body as the reference face.
            // Recreating a support can therefore reverse the winding.
            bool boxFirst=!base.inv || box.getUserIndex2()<floor.getUserIndex2();
            if(!refresh(pose,surface,size,bounds,boxFirst,keep))return false;
        }
        tick=frame;support=floor.getUserIndex2();
        if(!fresh)n=(pose.getBasis()*axis).normalized();
        x=V(n.y(),-n.x(),0).normalized();
        z=x.cross(n);
        auto mass=[&](V r,V s,V d){
            return 1/(top.inv+base.inv+d.dot(top.angular(r,d)+base.angular(s,d)));
        };
        V center(0,0,0);
        for(auto& p:pt){
            V q=fresh?p.a:pose*p.local,f=fresh?p.b:surface*p.floor;
            V c=(q+f)*.5f;
            center+=c*.25f;
            p.a=c-pose.getOrigin();p.b=c-surface.getOrigin();
            p.mass=mass(p.a,p.b,n);
            float gap=(q-f).dot(n);
            if(gap>.02f)return false;
            p.bias=btMax(0.f,gap/dt);
        }
        a=center-pose.getOrigin();b=center-surface.getOrigin();
        mx=mass(a,b,x);mz=mass(a,b,z);
        mt=1/n.dot(top.inertia*n+base.inertia*n);
        for(auto& p:pt){
            V d=p.a-a;
            p.radius=(d-n*d.dot(n)).length();
        }
        return true;
    }
    // Sample the four witnesses at the start of each position pass.
    // Apply the rotations in contact order, without adding any velocity.
    void project(btRigidBody& box,btRigidBody& floor,float beta) const {
        auto& t=box.getWorldTransform();
        auto& f=floor.getWorldTransform();
        // Round each impulse at the body's world position. Summing them
        // first keeps moving a resting box by several ULPs at large offsets.
        V origin=t.getOrigin(),base=f.getOrigin();
        bool changed=false;
        auto turn=t.getRotation(),other=f.getRotation();
        auto rotate=[](btQuaternion& q,V spin){
            float angle=spin.length();
            if(angle>1e-6f)q=(btQuaternion(spin,angle)*q).normalized();
        };
        for(auto& p:pt) {
            V q=t*p.local,r=f*p.floor;
            float depth=btMin(.2f,(r-q).dot(n)-.02f);
            if(depth<=0)continue;
            V c=(q+r)*.5f;
            V a=(c-t.getOrigin()).cross(n),b=(c-f.getOrigin()).cross(n);
            V u=box.getInvInertiaTensorWorld()*a,v=floor.getInvInertiaTensorWorld()*b;
            float lambda=beta*depth/(box.getInvMass()+floor.getInvMass()+a.dot(u)+b.dot(v));
            changed=true;
            origin+=n*(lambda*box.getInvMass());
            base-=n*(lambda*floor.getInvMass());
            rotate(turn,u*lambda);
            rotate(other,v*(-lambda));
        }
        auto apply=[](btRigidBody& body,V position,const btQuaternion& rotation){
            if(!body.getInvMass())return;
            auto& pose=body.getWorldTransform();
            pose.setOrigin(position);
            pose.setRotation(rotation);
            body.updateInertiaTensor();
        };
        if(changed){
            apply(box,origin,turn);
            apply(floor,base,other);
        }
    }
    // Return the witnesses used by the solver to direct-state queries.
    // A couple about the centroid carries the twist without a net force.
    void publish(btPersistentManifold& m,const btRigidBody& box,const btRigidBody& floor) const {
        bool first=m.getBody0()==&box;
        float arms=0;
        for(auto& p:pt)arms+=p.radius*p.radius;
        V shear=(x*fx+z*fz)*.25f;
        for(int i=0;i<4;i++){
            auto& p=pt[i];
            auto& cp=m.getContactPoint(i);
            cp.m_localPointA=first?p.local:p.floor;
            cp.m_localPointB=first?p.floor:p.local;
            V q=box.getWorldTransform()*p.local,f=floor.getWorldTransform()*p.floor;
            cp.m_positionWorldOnA=first?q:f;
            cp.m_positionWorldOnB=first?f:q;
            cp.m_normalWorldOnB=first?n:-n;
            cp.setDistance((q-f).dot(n));
            cp.m_appliedImpulse=p.load;
            V force=shear+n.cross(p.a-a)*(arms>0?twist/arms:0);
            cp.m_appliedImpulseLateral1=force.length();
            cp.m_appliedImpulseLateral2=0;
            if(cp.m_appliedImpulseLateral1>0)
                cp.m_lateralFrictionDir1=(first?force:-force)/cp.m_appliedImpulseLateral1;
        }
    }
    void solve(const Motion& top,const Motion& base,float mu,bool warm) {
        float dx=fx,dz=fz,dt=twist,limit=0,torque=0;
        if(!warm){
            for(auto& p:pt){limit+=p.load;torque+=p.radius*p.load;}
            limit*=mu;torque*=mu;
            V v=(top.v+top.w.cross(a))-(base.v+base.w.cross(b));
            float u=fx-mx*x.dot(v),w=fz-mz*z.dot(v);
            float sq=u*u+w*w;
            if(sq>limit*limit){float scale=limit/btSqrt(sq);u*=scale;w*=scale;}
            dx=u-fx;dz=w-fz;fx=u;fz=w;
        }
        V shear=x*dx+z*dz;
        top.apply(a,shear);base.apply(b,-shear);
        if(!warm){
            float prev=twist;
            twist=btClamped(prev-mt*n.dot(top.w-base.w),-torque,torque);
            dt=twist-prev;
        }
        top.w+=top.inertia*n*dt;
        base.w-=base.inertia*n*dt;
        for(auto& p:pt){
            float delta=p.load;
            if(!warm){
                V v=(top.v+top.w.cross(p.a))-(base.v+base.w.cross(p.b));
                float prev=p.load;
                p.load=btMax(0.f,prev-p.mass*(n.dot(v)+p.bias));
                delta=p.load-prev;
            }
            top.apply(p.a,n*delta);base.apply(p.b,-n*delta);
        }
    }
};
