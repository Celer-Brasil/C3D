// Compiled into a game's module only when it contains a VehicleBody3D.
// A single GJK witness on a long edge produces an off-center impulse when
// the nose lands on a ramp. Sample around the normal until the manifold
// supports the edge. The mesh callback always passes the convex shape first.
struct ChassisContacts final : btCollisionAlgorithmCreateFunc {
    btConvexConvexAlgorithm::CreateFunc *standard;
    btConvexConvexAlgorithm::CreateFunc edge;
    ChassisContacts():
        standard(static_cast<btConvexConvexAlgorithm::CreateFunc*>(
            config->getCollisionAlgorithmCreateFunc(BOX_SHAPE_PROXYTYPE,TRIANGLE_SHAPE_PROXYTYPE))),
        edge(standard->m_pdSolver) {
        edge.m_numPerturbationIterations=6;
        edge.m_minimumPointsPerturbationThreshold=2;
        dispatcher->registerCollisionCreateFunc(BOX_SHAPE_PROXYTYPE,TRIANGLE_SHAPE_PROXYTYPE,this);
    }
    btCollisionAlgorithm* CreateCollisionAlgorithm(btCollisionAlgorithmConstructionInfo& ci,
            const btCollisionObjectWrapper* a,const btCollisionObjectWrapper* b) override {
        auto* car=static_cast<ChassisVelocity*>(a->getCollisionObject()->getUserPointer());
        auto* factory=car && car->edgeContacts?&edge:standard;
        return factory->CreateCollisionAlgorithm(ci,a,b);
    }
};
ChassisContacts* chassisContacts;

// Bullet's default raycaster loses the contact object and ignores Godot masks.
struct Chassis final : btVehicleRaycaster {
    Body& body;
    Chassis* next;
    btRaycastVehicle::btVehicleTuning tuning;
    btRaycastVehicle vehicle;
    btAlignedObjectArray<int> ground;
    int cursor=0;
    // VehicleBody3D synchronizes its node before applying wheel impulses.
    ChassisVelocity incoming;
    Chassis(Body& a,Chassis* head):body(a),next(head),vehicle(tuning,a.r,this) {
        incoming={a.r->getLinearVelocity(),a.r->getAngularVelocity()};
        a.r->setUserPointer(&incoming);
        if(!chassisContacts) chassisContacts=new ChassisContacts;
        vehicle.setCoordinateSystem(0,1,2);
        w3->addVehicle(&vehicle);
    }
    ~Chassis() { body.r->setUserPointer(nullptr); w3->removeVehicle(&vehicle); }
    void prepareEdges() {
        // Recover initial overlaps using Bullet's normal margin. Changing
        // the support shape while contacts are cached can trap a trailer.
        for(int i=0;i<dispatcher->getNumManifolds();++i) {
            auto* m=dispatcher->getManifoldByIndexInternal(i);
            if((m->getBody0()==body.r || m->getBody1()==body.r) && m->getNumContacts())
                return;
        }
        // Retain the outside dimensions, with less corner rounding so the
        // rear edge is not missed as the slope changes under the chassis.
        for(int i=0;i<body.shape->getNumChildShapes();++i) {
            auto* shape=body.shape->getChildShape(i);
            if(shape->getShapeType()==BOX_SHAPE_PROXYTYPE && shape->getMargin()>.001f)
                shape->setMargin(.001f);
        }
        incoming.edgeContacts=true;
    }
    void* castRay(const btVector3& from,const btVector3& to,btVehicleRaycasterResult& result) override {
        struct Filter final : btCollisionWorld::ClosestRayResultCallback {
            Body& car;
            int child=-1;
            btScalar addSingleResult(btCollisionWorld::LocalRayResult& hit,bool worldNormal) override {
                // Bullet reports a compound convex child's slot as the triangle
                // index, with shapePart=-1. Mesh face numbers are not slots.
                auto* info=hit.m_localShapeInfo;
                child=info && info->m_shapePart<0?info->m_triangleIndex:-1;
                return ClosestRayResultCallback::addSingleResult(hit,worldNormal);
            }
            Filter(const btVector3& p,const btVector3& q,Body& a):
                ClosestRayResultCallback(p,q),car(a) {}
            bool needsCollision(btBroadphaseProxy* proxy) const override {
                int i=static_cast<btCollisionObject*>(proxy->m_clientObject)->getUserIndex();
                return bodies[i].space==car.space && &bodies[i]!=&car && bodies[i].type!=3 && (car.mask&bodies[i].layer)
                    && !ignores(&car-bodies,i);
            }
        } cb(from,to,body);
        w3->rayTest(from,to,cb);
        if(!cursor) {
            incoming.linear=body.r->getLinearVelocity();
            incoming.angular=body.r->getAngularVelocity();
            if(!incoming.edgeContacts) prepareEdges();
        }
        int& slot=ground[cursor++];
        if(cursor==ground.size()) cursor=0;
        slot=0;
        if(!cb.hasHit()) return nullptr;
        slot=1+cb.m_collisionObject->getUserIndex();
        result.m_hitPointInWorld=cb.m_hitPointWorld;
        result.m_hitNormalInWorld=cb.m_hitNormalWorld.normalized();
        result.m_distFraction=cb.m_closestHitFraction;
        auto& surface=bodies[slot-1];
        // Convex casts against large box faces can introduce a tiny
        // lateral normal, spuriously switching a straight brake into a skid.
        // Refine the selected hit in the box's own frame.
        int count=surface.shape->getNumChildShapes();
        int child=count==1?0:cb.child;
        if(child>=0 && child<count) {
            auto* shape=surface.shape->getChildShape(child);
            if(shape->getShapeType()==BOX_SHAPE_PROXYTYPE) {
                auto half=static_cast<btBoxShape*>(shape)->getHalfExtentsWithMargin();
                auto frame=surface.r->getWorldTransform()*surface.shape->getChildTransform(child);
                btVector3 inward;
                btScalar fraction=1;
                if(btRayAabb(frame.invXform(from),frame.invXform(to),-half,half,fraction,inward)
                        && !inward.fuzzyZero()) {
                    result.m_distFraction=fraction;
                    result.m_hitPointInWorld=from.lerp(to,fraction);
                    result.m_hitNormalInWorld=frame.getBasis()*(-inward);
                }
            }
        }
        return surface.r;
    }
};
Chassis* cars;
void releaseCar(Body& body) {
    for(auto** p=&cars;*p;p=&(*p)->next) {
        auto* c=*p;
        if(&c->body==&body) { *p=c->next; delete c; return; }
    }
}
uint32_t wheelCommand(Body& a,int op,int index) {
    auto* c=cars;
    while(c && &c->body!=&a) c=c->next;
    if(!c && op==150) cars=c=new Chassis(a,cars);
    if(!c) return 0;
    auto& car=c->vehicle;
    if(op==150 && index==car.getNumWheels()) {
        if(f(9)<=0 || f(10)<0) return 0;
        car.addWheel(xyz(),xyz(3),xyz(6),f(10),f(9),c->tuning,false);
        c->ground.push_back(0);
    }
    if(unsigned(index)>=unsigned(car.getNumWheels())) return 0;
    auto& wheel=car.getWheelInfo(index);
    auto& ray=wheel.m_raycastInfo;
    switch(op) {
        case 150: {
            auto* center=static_cast<btVector3*>(a.shape->getUserPointer());
            wheel.m_chassisConnectionPointCS=xyz()-(center?*center:btVector3(0,0,0));
            wheel.m_wheelsRadius=f(9);
            wheel.m_suspensionRestLength1=f(10);
            wheel.m_suspensionStiffness=f(11);
            wheel.m_maxSuspensionTravelCm=f(12)*100;
            wheel.m_maxSuspensionForce=f(13);
            wheel.m_wheelsDampingCompression=f(14);
            wheel.m_wheelsDampingRelaxation=f(15);
            wheel.m_frictionSlip=f(16);
            wheel.m_rollInfluence=f(17);
            return 1;
        }
        case 151:
            car.applyEngineForce(f(0),index);
            car.setBrake(f(1),index);
            car.setSteeringValue(f(2),index);
            a.r->activate(true);
            return 1;
        case 152:return c->ground[index];
        // Godot exposes RPM before the per-step free-spin decay.
        case 153:return q(wheel.m_deltaRotation/0.99f);
        case 154:return q(wheel.m_skidInfo);
        case 155:return q(ray.m_suspensionLength);
        case 156:return q(wheel.m_rotation);
        case 157:case 158:case 159:return q(ray.m_contactPointWS[op-157]);
        case 160:case 161:case 162:return q(ray.m_contactNormalWS[op-160]);
    }
    return 0;
}
