// Included in b2_island.cpp. In a stack, rounding a centre to metres
// can change which corner survives clipping several impacts later. Keep
// the contact solve in Godot's pixel units, reusing Box2D's island rows.
struct PixelStack {
    using V=b2Vec2;
    using Row=b2ContactVelocityConstraint;
    using Point=StackContact::Witness;
    b2Body** bodies;
    b2Contact** contacts;
    Row* rows;
    b2Position* bias;
    b2Velocity* velocities;
    float maxBiasSpin;
    // Once the upper link slides onto a side it no longer carries
    // the vertical load. Walk the supporting branch from the floor.
    int verticalEnd(int nc) {
        if(nc<3 || rows[nc-1].invMassA)return 0;
        for(int i=0;i<nc-1;i++) {
            if(rows[i].indexA!=rows[i+1].indexB)return 0;
        }
        auto& top=history(0);
        if(!top.pixels || b2Abs(top.point[0].n.y)>.70710678f)return 0;
        return nc-1;
    }

    // Preserve the Q16.16 inputs of the metre-based solver. On ramps
    // even a small change in gravity can flip a touching corner.
    static float fixed(float v) {
        return b2Abs(v)<128.f ? floorf(v*65536.f+.5f)/65536.f : v;
    }
    StackContact& history(int i) {
        return static_cast<b2PolygonContact*>(contacts[i])->stack;
    }
    static V half(b2Body* b) {
        return 100.f*static_cast<b2PolygonShape*>(b->GetFixtureList()->GetShape())->m_vertices[2];
    }
    static float inertia(b2Body* b) {
        V size=2.f*half(b);
        return b->GetMass()*size.LengthSquared()/12.f;
    }
    // A hard landing can rock a previously stacked box through 30 degrees.
    // Keep the narrower entry cone for new bodies and fixed surfaces.
    static bool upright(b2Fixture* f) {
        auto* b=f->GetBody();
        float tilt=b->pixelStack && b->GetMass()?.5f:.2f;
        return uprightBox(f->GetShape(),b->GetTransform(),tilt);
    }
    bool accepts(int nb,int nc) {
        bool stack=false;
        for(int i=0;i<nb;i++) {
            auto* b=bodies[i];
            auto* f=b->GetFixtureList();
            if(!f || f->GetNext() || f->IsSensor() || b->IsBullet() ||
               b->GetType()==b2_kinematicBody || b->GetTransform().q.c<0 ||
               !upright(f))return false;
            auto* p=static_cast<b2PolygonShape*>(f->GetShape());
            if(p->m_vertices[0]!=-p->m_vertices[2] || b->GetLocalCenter()!=V(0,0))return false;
            if(b->GetMass()) {
                if(b->IsFixedRotation() ||
                   b2Abs(inertia(b)-10000.f*b->GetInertia())>1e-5f*inertia(b))return false;
                stack|=b->pixelStack;
                for(auto* e=b->GetContactList();!stack && e;e=e->next)
                    stack=e->other->GetMass() && e->contact->IsTouching() &&
                          !e->contact->GetFixtureA()->IsSensor() && !e->contact->GetFixtureB()->IsSensor() &&
                          upright(e->contact->GetFixtureA()) && upright(e->contact->GetFixtureB());
            }
        }
        for(int i=0;i<nc;i++) {
            auto* c=contacts[i];
            b2WorldManifold wm;
            c->GetWorldManifold(&wm);
            if(c->GetRestitution() || c->GetTangentSpeed() || (wm.normal.y>=-.86f &&
               !(rows[i].invMassA && (bodies[rows[i].indexA]->pixelStack || bodies[rows[i].indexB]->pixelStack))) ||
               !rows[i].invMassB)return false;
            stack|=rows[i].invMassA!=0;
        }
        return stack;
    }
    void reset(int nb,int nc) {
        for(int i=0;i<nb;i++)if(bodies[i]->GetMass())bodies[i]->pixelStack=false;
        for(int i=0;i<nc;i++) {
            rows[i].friction=fixed(rows[i].friction);
            if(contacts[i]->GetFixtureA()->GetType()==b2Shape::e_polygon &&
               contacts[i]->GetFixtureB()->GetType()==b2Shape::e_polygon)history(i).pixels=0;
        }
    }
    void begin(int i,float h,V gravity,V force,float torque) {
        auto* b=bodies[i];
        if(!b->pixelStack || .01f*b->pixelPosition!=b->GetPosition())
            b->pixelPosition=100.f*b->GetPosition();
        if(!b->pixelStack || .01f*b->pixelVelocity!=b->GetLinearVelocity())
            b->pixelVelocity=100.f*b->GetLinearVelocity();
        b->pixelStack=true;
        bias[i].c.SetZero();
        bias[i].a=0;
        auto& v=velocities[i];
        v.v=b->pixelVelocity;
        v.w=b->GetAngularVelocity();
        if(b->GetMass()){
            v.v*=b2Max(0.f,1-h*b->GetLinearDamping());
            v.v+=h*(100.f*(b->GetGravityScale()*gravity+(1.f/b->GetMass())*force));
            v.w*=b2Max(0.f,1-h*b->GetAngularDamping());
            v.w+=h*torque/b->GetInertia();
        }
    }
    void finish(int i,float h) {
        auto* b=bodies[i];
        auto& v=velocities[i];
        auto& p=bias[i];
        auto r=b->GetTransform().q;
        if(!b->GetMass()) {
            p.c=b->GetWorldCenter();
            p.a=b->GetAngle();
            v.v=b->GetLinearVelocity();
            return;
        }
        V delta=h*(v.v+p.c);
        float spin=h*(v.w+p.a);
        if(delta.LengthSquared()>10000.f*b2_maxTranslationSquared) {
            float scale=100.f*b2_maxTranslation/delta.Length();
            delta*=scale;
            v.v*=scale;
        }
        if(b2Abs(spin)>b2_maxRotation) {
            float scale=b2_maxRotation/b2Abs(spin);
            spin*=scale;
            v.w*=scale;
        }
        b->pixelPosition+=delta;
        b->pixelVelocity=v.v;
        p.c=.01f*b->pixelPosition;
        p.a=atan2f(r.s,r.c)+spin;
        v.v*=.01f;
    }
    static V unit(V p) {
        float len=p.Length();
        return len?V(p.x/len,p.y/len):p;
    }
    void push(Row& row,b2VelocityConstraintPoint& p,V j) {
        auto& a=velocities[row.indexA];
        auto& b=velocities[row.indexB];
        a.v-=row.invMassA*j;
        a.w-=row.invIA*b2Cross(p.rA,j);
        b.v+=row.invMassB*j;
        b.w+=row.invIB*b2Cross(p.rB,j);
    }
    void prepare(int i,float h) {
        auto& row=rows[i];
        auto& cache=history(i);
        cache.count=0;
        auto& count=cache.pixels;
        auto* a=bodies[row.indexA];
        auto* b=bodies[row.indexB];
        row.invIA=row.invMassA?1.f/inertia(a):0;
        row.invIB=1.f/inertia(b);
        V o=b->pixelPosition-a->pixelPosition,ha=half(a),hb=half(b);
        auto A=a->GetTransform().q,B=b->GetTransform().q;
        float depth[2];
        int old=count;
        count=0;
        for(int j=0;j<old;j++)if(cache.fresh & (1<<j)){
            auto p=cache.point[j];
            V x=b2Mul(A,p.a),y=b2Mul(B,p.b)+o;
            float d=b2Dot(x-y,p.n);
            if(d< -1.5f || (y+d*p.n-x).LengthSquared()>2.25f)continue;
            cache.point[count]=p;
            depth[count++]=d;
        }
        cache.fresh=0;
        auto insert=[&](V x,V y) {
            Point p{b2MulT(A,x),b2MulT(B,y-o),unit(x-y),{0,0}};
            float d=b2Dot(b2Mul(A,p.a)-(b2Mul(B,p.b)+o),p.n);
            int slot=-1;
            float shallow=d;
            for(int j=0;j<count;j++){
                auto& q=cache.point[j];
                if((p.a-q.a).LengthSquared()<1 && (p.b-q.b).LengthSquared()<1) {
                    p.impulse=q.impulse;
                    p.bias=q.bias;
                    slot=j;
                    break;
                }
                if(count==2 && depth[j]<shallow){slot=j;shallow=depth[j];}
            }
            if(slot<0 && count<2)slot=count++;
            if(slot<0)return;
            cache.point[slot]=p;
            depth[slot]=d;
            cache.fresh|=1<<slot;
        };
        // A replaced support can overlap the falling rectangle so deeply
        // that separating along a side costs less than lifting the top.
        // Project transformed corners, including the relative translation.
        V x=b2Mul(A,ha),y=b2Mul(A,V(ha.x,-ha.y));
        V u=b2Mul(B,hb),v=b2Mul(B,V(hb.x,-hb.y));
        V b0=o+u,b1=o-u,b2=o+v,b3=o-v;
        V n;
        float best=b2_maxFloat;
        auto test=[&](V axis) {
            float ra=b2Max(b2Abs(b2Dot(axis,x)),b2Abs(b2Dot(axis,y)));
            float d0=b2Dot(axis,b0),d1=b2Dot(axis,b1),d2=b2Dot(axis,b2),d3=b2Dot(axis,b3);
            float hi=b2Max(b2Max(d0,d1),b2Max(d2,d3))+ra;
            float lo=ra-b2Min(b2Min(d0,d1),b2Min(d2,d3));
            float d=b2Min(hi,lo);
            if(d<best){best=d;n=hi<lo?axis:-axis;}
        };
        test(unit(A.GetXAxis()));
        test(unit(A.GetYAxis()));
        test(unit(B.GetXAxis()));
        test(unit(B.GetYAxis()));
        if(best<=0){count=0;return;}

        // Each support is a single vertex or a segment. Keep the local
        // positive endpoint first, including on the negative face.
        auto support=[](b2Rot r,V h,V dir,V origin,V* out) {
            V local=unit(b2MulT(r,dir));
            V p(local.x<0?-h.x:h.x,local.y<0?-h.y:h.y);
            int k=b2Abs(local.x)>.99998f?1:b2Abs(local.y)>.99998f?0:-1;
            if(k>=0)p(k)=h(k);
            out[0]=b2Mul(r,p)+origin;
            if(k<0)return 1;
            p(k)=-h(k);
            out[1]=b2Mul(r,p)+origin;
            return 2;
        };
        V sa[2],sb[2];
        int na=support(A,ha,-n,V(0,0),sa),nb=support(B,hb,n,o,sb);
        auto project=[](V p,V* edge) {
            V d=edge[1]-edge[0];
            return edge[0]+(b2Dot(p-edge[0],d)/b2Dot(d,d))*d;
        };
        if(na==1)insert(sa[0],nb==1?sb[0]:project(sa[0],sb));
        else if(nb==1)insert(project(sb[0],sa),sb[0]);
        else {
            // The two interior endpoints along the tangent delimit the overlap.
            V t=b2Cross(n,1.f);
            V points[]={sa[0],sa[1],sb[0],sb[1]};
            int order[]={0,1,2,3};
            for(int j=1;j<4;j++)for(int k=j;k>0 &&
                    b2Dot(t,points[order[k]])<b2Dot(t,points[order[k-1]]);k--)
                b2Swap(order[k],order[k-1]);
            for(int j=1;j<=2;j++){
                V a=points[order[j]],b=a;
                if(order[j]<2)b=a-(b2Dot(n,a)-b2Dot(n,sb[0]))*n;
                else a=b-(b2Dot(n,b)-b2Dot(n,sa[0]))*n;
                if(b2Dot(n,a)<=b2Dot(n,b)-1e-5f)insert(a,b);
            }
        }
        for(int j=0;j<count;j++) {
            auto& w=cache.point[j];
            auto& p=row.points[j];
            if(depth[j]<=0){p.velocityBias=-1;continue;}
            p.rA=b2Mul(A,w.a);
            p.rB=(b2Mul(B,w.b)+o)-o;
            auto mass=[&](V axis){
                float u=b2Dot(p.rA,axis),v=b2Dot(p.rB,axis);
                return 1.f/((row.invMassA+row.invMassB)+
                      (row.invIA*(p.rA.LengthSquared()-u*u)+row.invIB*(p.rB.LengthSquared()-v*v)));
            };
            auto t=b2Cross(w.n,1.f);
            p.normalMass=mass(w.n);
            p.tangentMass=mass(t);
            p.velocityBias=.8f*(1.f/h)*b2Max(0.f,depth[j]-.3f);
            push(row,p,w.impulse.x*w.n+w.impulse.y*t);
        }
    }
    void solve(int i) {
        auto& row=rows[i];
        auto& cache=history(i);
        auto& a=bias[row.indexA];
        auto& b=bias[row.indexB];
        auto& va=velocities[row.indexA];
        auto& vb=velocities[row.indexB];
        for(int j=0;j<cache.pixels;j++){
            auto& p=row.points[j];
            if(p.velocityBias<0)continue;
            auto& w=cache.point[j];
            auto error=[&](){
                return p.velocityBias-b2Dot(b.c+b2Cross(b.a,p.rB)-a.c-b2Cross(a.a,p.rA),w.n);
            };
            auto update=[](float& value,float change){
                float old=value;
                value=b2Max(old+change,0.f);
                return value-old;
            };
            V correction=update(w.bias.x,error()*p.normalMass)*w.n;
            a.c-=row.invMassA*correction;
            // GodotPhysics2D caps only the positive angular increment per impulse.
            a.a+=b2Min(-row.invIA*b2Cross(p.rA,correction),maxBiasSpin);
            b.c+=row.invMassB*correction;
            b.a+=b2Min(row.invIB*b2Cross(p.rB,correction),maxBiasSpin);
            float e=error();
            if(b2Abs(e)>.001f){
                V extra=update(w.bias.y,e/(row.invMassA+row.invMassB))*w.n;
                a.c-=row.invMassA*extra;
                b.c+=row.invMassB*extra;
            }
            V dv=vb.v+b2Cross(vb.w,p.rB)-va.v-b2Cross(va.w,p.rA);
            V t=b2Cross(w.n,1.f);
            float load=update(w.impulse.x,-b2Dot(w.n,dv)*p.normalMass);
            float before=w.impulse.y,limit=row.friction*w.impulse.x;
            w.impulse.y=b2Clamp(before-b2Dot(t,dv)*p.tangentMass,-limit,limit);
            push(row,p,load*w.n+(w.impulse.y-before)*t);
        }
    }
    void publish(int i) {
        auto& row=rows[i];
        auto& cache=history(i);
        auto* m=contacts[i]->GetManifold();
        for(int j=0;j<row.pointCount;j++){
            V impulse(0,0);
            if(j<cache.pixels && row.points[j].velocityBias>=0)impulse=.01f*cache.point[j].impulse;
            m->points[j].normalImpulse=row.points[j].normalImpulse=impulse.x;
            m->points[j].tangentImpulse=row.points[j].tangentImpulse=impulse.y;
        }
    }
};
