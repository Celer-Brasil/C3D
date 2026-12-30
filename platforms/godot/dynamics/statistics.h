// Compute connected components only on demand. Static ground must not merge
// otherwise independent stacks into a single island.
static unsigned processInfo(int dim,int what) {
    if(what<0 || what>2) return 0;
    auto* parent=what==2?new int16_t[capacity]:nullptr;
    unsigned active=0,pairs=0,islands=0;
    for(int i=0;i<capacity;i++) {
        const Body& a=bodies[i];
        bool awake=false;
        if(a.dim==dim && a.type==1 && a.space>=0) {
#ifdef C3D_BOX
            if(a.b) awake=a.b->IsAwake();
#endif
#ifdef C3D_BULLET
            if(a.r) awake=a.r->isInWorld() && a.r->isActive();
#endif
        }
        if(awake) ++active;
        if(parent) parent[i]=awake?i:-1;
    }
    if(!what) return active;
    islands=active;
    auto link=[&](int i,int j,bool collision) {
        if(unsigned(i)>=capacity || unsigned(j)>=capacity) return;
        if(collision) ++pairs;
        if(!parent || parent[i]<0 || parent[j]<0) return;
        while(i!=parent[i]) i=parent[i];
        while(j!=parent[j]) j=parent[j];
        if(i!=j) {parent[i]=j;--islands;}
    };
#ifdef C3D_BOX
    if(dim==2 && w2) {
        for(auto* c=w2->GetContactList();c;c=c->GetNext())
            if(c->IsTouching() && c->IsEnabled())
                link(c->GetFixtureA()->GetBody()->GetUserData().pointer,
                     c->GetFixtureB()->GetBody()->GetUserData().pointer,true);
        if(parent) for(auto* j=w2->GetJointList();j;j=j->GetNext())
            link(j->GetBodyA()->GetUserData().pointer,j->GetBodyB()->GetUserData().pointer,false);
    }
#endif
#ifdef C3D_BULLET
    if(dim==3 && w3) {
        for(int i=0;i<dispatcher->getNumManifolds();i++) {
            auto* m=dispatcher->getManifoldByIndexInternal(i);
            if(m->getNumContacts()) link(m->getBody0()->getUserIndex(),m->getBody1()->getUserIndex(),true);
        }
        if(parent) for(int i=0;i<w3->getNumConstraints();i++) {
            auto* j=w3->getConstraint(i);
            link(j->getRigidBodyA().getUserIndex(),j->getRigidBodyB().getUserIndex(),false);
        }
    }
#endif
    delete[] parent;
    return what==1?pairs:islands;
}
