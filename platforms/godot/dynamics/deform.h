// Particle and distance-constraint solver for a single indexed triangle surface.
// Positions are in world metres. Only games with SoftBody3D compile this file.
struct Particle {
    btVector3 p,old,v,force;
    bool fixed;
};
struct Link { int i,j; float length; };
struct Triangle { int i,j,k; };
struct Fabric {
    int slot,size,initialized=0;
    Fabric* next;
    Particle* pts;
    btAlignedObjectArray<Link> edges;
    btAlignedObjectArray<Triangle> faces;
    Fabric(int id,int n,Fabric* tail):slot(id),size(n),next(tail),pts(new Particle[n]) {}
    ~Fabric(){delete[] pts;}
    void solve(float dt,int iterations) {
        const auto gravity=xyz();
        const float invMass=size/f(3),damping=f(4),drag=f(5),pressure=f(6);
        const float stiffness=f(7),scale=1.f-f(8);
        if(pressure || drag) for(int i=0;i<faces.size();i++) {
            auto& t=faces[i];
            auto& a=pts[t.i]; auto& b=pts[t.j]; auto& c=pts[t.k];
            auto normal=(b.p-a.p).cross(c.p-a.p);
            float area2=normal.length();
            if(area2<1e-7f) continue;
            auto force=(pressure-drag*normal.dot(a.v+b.v+c.v)/(3*area2))*(normal/6);
            a.force+=force; b.force+=force; c.force+=force;
        }
        for(int i=0;i<size;i++) {
            auto& a=pts[i];
            a.old=a.p;
            if(!a.fixed) {
                a.v+=(gravity+invMass*a.force)*dt;
                a.p+=dt*a.v;
            }
            a.force.setZero();
        }
        for(int pass=0;pass<iterations;pass++) for(int j=0;j<edges.size();j++) {
            auto& e=edges[j];
            auto& a=pts[e.i];auto& b=pts[e.j];
            if(a.fixed && b.fixed) continue;
            auto delta=b.p-a.p;
            float length=delta.length();
            if(length<1e-7f) continue;
            auto change=delta*((1-scale*e.length/length)*stiffness*((a.fixed||b.fixed)?1.f:0.5f));
            if(!a.fixed) a.p+=change;
            if(!b.fixed) b.p-=change;
        }
        struct Sweep final : btCollisionWorld::ClosestRayResultCallback {
            Sweep(const btVector3& a,const btVector3& b):ClosestRayResultCallback(a,b) {}
            bool needsCollision(btBroadphaseProxy* proxy) const override {
                int id=static_cast<btCollisionObject*>(proxy->m_clientObject)->getUserIndex();
                return bodies[id].space==reg[11] && !(exclusions[id>>5]&(1u<<(id&31))) && bodies[id].type!=3 &&
                    (bodies[id].layer&reg[9]);
            }
        };
        for(int i=0;i<size;i++) {
            auto& a=pts[i];
            if(a.fixed) continue;
            if(w3 && reg[9] && a.old.distance2(a.p)>1e-12f) {
                Sweep s(a.old,a.p);
                w3->rayTest(a.old,a.p,s);
                if(s.hasHit()) a.p=s.m_hitPointWorld+0.001f*s.m_hitNormalWorld;
            }
            a.v=(a.p-a.old)*((1-damping)/dt);
        }
    }
};
Fabric* fabrics;
void freeFabric(int slot) {
    for(auto** p=&fabrics;*p;p=&(*p)->next) {
        auto* m=*p;
        if(m->slot==slot) { *p=m->next; delete m;return; }
    }
}
uint32_t fabricCommand(int id,int op,int arg) {
    if(op==170) {
        if(arg<3 || arg>2048 || id>=capacity) return 0;
        freeFabric(id);
        fabrics=new Fabric(id,arg,fabrics);
        return 1;
    }
    auto* m=fabrics;
    while(m && m->slot!=id) m=m->next;
    if(!m) return 0;
    if(op==181) {freeFabric(id);return 1;}
    if(op==171 && arg==m->initialized && arg<m->size) {
        auto& a=m->pts[m->initialized++];
        a.p=a.old=xyz();a.v.setZero();a.force.setZero();a.fixed=reg[3]!=0;
        return 1;
    }
    if(m->initialized!=m->size) return 0;
    if(op==188 && (arg==1 || arg==2)) {
        for(int i=0;i<m->size;i++) {
            auto& a=m->pts[i];
            if(!a.fixed) a.v=arg==1?xyz():xyz().cross(a.p-xyz(3));
        }
        return 1;
    }
    if(op==189 && unsigned(arg)<3) {
        float total=0;
        for(int i=0;i<m->size;i++) total+=m->pts[i].v[arg];
        return q(total/m->size);
    }
    if(op==175) {
        if(f(3)<=0 || f(4)<0 || f(4)>1 || f(7)<0 || f(7)>1 || arg<1 || arg>60 || reg[10]<=0) return 0;
        m->solve(1.f/reg[10],arg);
        for(auto& bits:exclusions) bits=0;
        return 1;
    }
    if(op==176 || op==177) {
        if(f(3)<=0 || arg>=m->size || arg< -1) return 0;
        for(int i=arg<0?0:arg;i<(arg<0?m->size:arg+1);i++) {
            auto& a=m->pts[i];
            if(a.fixed) continue;
            auto value=xyz()*(arg<0?1.f/m->size:1.f);
            if(op==176) a.force+=value;
            else a.v+=value*(m->size/f(3));
        }
        return 1;
    }
    if(arg<0 || arg>=m->size) return 0;
    auto& a=m->pts[arg];
    if(op==174) {a.fixed=reg[0]!=0;a.v.setZero();if(reg[1]) a.p=xyz(2);return 1;}
    if(op>=178 && op<=180) return q(a.p[op-178]);
    if(reg[0]<0 || reg[0]>=m->size) return 0;
    if(op==172 && reg[1]>=0 && reg[1]<m->size) {
        m->faces.push_back({arg,reg[0],reg[1]});return 1;
    }
    if(op==173) {
        m->edges.push_back({arg,reg[0],a.p.distance(m->pts[reg[0]].p)});return 1;
    }
    return 0;
}
