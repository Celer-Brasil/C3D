// ABI CLRN. The low byte selects the operation, upper bits select a body.
// Inputs are staged in registers 32..95. Units are metres, seconds and radians.
#include <stdint.h>
#include <math.h>
#ifdef C3D_BOX
#include <box2d/box2d.h>
#include <box2d/b2_distance.h>
#endif
#ifdef C3D_BULLET
#include <btBulletDynamicsCommon.h>
#include <BulletCollision/NarrowPhaseCollision/btRaycastCallback.h>
#include "joint_rows.h"
#include "contacts.h"
#include "grid_tree.h"
#ifdef C3D_VEHICLES
#include <BulletCollision/CollisionDispatch/btConvexConvexAlgorithm.h>
#include <BulletDynamics/Vehicle/btRaycastVehicle.h>
#endif
#endif
namespace {
constexpr int capacity = 1024;
struct Body {
    int dim, type;
    uint32_t layer, mask;
    float mass;
    uint32_t sample[13];
    int16_t space; // 0 = scene, -1 = detached or suspended
    bool sampled;
    uint8_t material; // bit 0 rough, bit 1 absorbent
#ifdef C3D_BOX
    b2Body* b;
#endif
#ifdef C3D_BULLET
    btRigidBody* r;
    btCompoundShape* shape;
#endif
};
Body bodies[capacity];
#ifdef C3D_VEHICLES
struct ChassisVelocity { btVector3 linear,angular; bool edgeContacts=false; };
#endif
#ifdef C3D_BULLET
// Godot exposes the node origin. Bullet stores a centre-of-mass transform.
// The optional offset belongs to the compound, even for one centred shape.
btVector3 nodePosition(const Body& a) {
    auto* offset=static_cast<btVector3*>(a.shape->getUserPointer());
    auto& t=a.r->getWorldTransform();
    return offset?t.getOrigin()-t.getBasis()*(*offset):t.getOrigin();
}
// Bullet's compound AABB ignores the distance to the selected mass center.
// Child poses are already relative to that center. Accumulate the diagonal
// of R I R^T and the parallel-axis term at uniform density. Bullet accepts
// only diagonal inertia in the body's local frame.
bool boxInertia(const btCompoundShape& shape,float mass,btVector3& inertia) {
    btVector3 sum(0,0,0);
    float volume=0;
    for(int i=0;i<shape.getNumChildShapes();++i) {
        const auto* child=shape.getChildShape(i);
        if(child->getShapeType()!=BOX_SHAPE_PROXYTYPE) return false;
        const auto h=static_cast<const btBoxShape*>(child)->getHalfExtentsWithMargin();
        const float weight=h.x()*h.y()*h.z();
        const auto& t=shape.getChildTransform(i);
        const auto& p=t.getOrigin();
        const btVector3 square=h*h;
        const btVector3 local(square.y()+square.z(),square.x()+square.z(),square.x()+square.y());
        for(int axis=0;axis<3;++axis) {
            const auto& row=t.getBasis()[axis];
            const float u=p[(axis+1)%3],v=p[(axis+2)%3];
            sum[axis]+=weight*((row*row).dot(local)/3.f+u*u+v*v);
        }
        volume+=weight;
    }
    if(volume<=0) return false;
    inertia=sum*(mass/volume);
    return true;
}
#endif
struct Exception { int from,to; Exception* next; };
Exception* exceptions;
bool ignores(int a,int b) {
    for(auto* e=exceptions;e;e=e->next)
        if((e->from==a && e->to==b) || (e->from==b && e->to==a)) return true;
    return false;
}
void clearExceptions(int from,int to=-1) {
    auto** link=&exceptions;
    while(*link) {
        auto* e=*link;
        if(to<0 ? (e->from==from || e->to==from) : (e->from==from && e->to==to)) {
            *link=e->next; delete e;
        } else link=&e->next;
    }
}
int32_t reg[64];
bool paused2,paused3;
int iterations2=8,iterations3=10,positionSteps=2;
float contactBias=.2f;
// Optional second register bank, consumed by the next joint construction.
// Local frames must survive changes to a motor while the bodies are moving.
float jointData[45];
int pendingJoint;
int jointPriority;
float jointProjection;
uint32_t packed(int lo,int hi) { return uint16_t(lo) | (uint32_t(hi)<<16); }
// Register tags select Q16.16, Q8.24 or Q4.28 for field/material coefficients.
uint8_t extraBits[21];
float coefficient(int i) { return float(reg[i])/float(65536u<<extraBits[i]); }
float f(int i) { return float(reg[i])/65536; }
uint32_t q(float x) {
    if (!__builtin_isfinite(x)) return 0;
    return uint32_t(int32_t(x>32767 ? 2147418112 : x< -32768 ? INT32_MIN : x*65536));
}
// Compare the same fixed-point values that the script can see. A body can
// remain awake without changing a single visible component (e.g. a stack).
// Bits: position, rotation, velocity, spin, awake. 112..124 read this snapshot.
uint32_t snapshot(Body& a) {
    uint32_t changes=0;
    auto update=[&](int i, float x, unsigned bit) {
        auto value=q(x);
        if (!a.sampled || value!=a.sample[i]) changes |= bit;
        a.sample[i]=value;
    };
#ifdef C3D_BOX
    if (a.b) {
        const auto& p=a.b->GetPosition();
        const auto& v=a.b->GetLinearVelocity();
        update(0,p.x,1); update(1,p.y,1); update(5,a.b->GetAngle(),2);
        update(6,v.x,4); update(7,v.y,4); update(11,a.b->GetAngularVelocity(),8);
        if(a.b->IsAwake()) changes |= 16;
    }
#endif
#ifdef C3D_BULLET
    if (a.r) {
        const auto rot=a.r->getOrientation();
        const auto pos=nodePosition(a);
        auto* linear=&a.r->getLinearVelocity();
        auto* angular=&a.r->getAngularVelocity();
#ifdef C3D_VEHICLES
        if(auto* car=static_cast<ChassisVelocity*>(a.r->getUserPointer())) {
            linear=&car->linear;
            angular=&car->angular;
        }
#endif
        for (int i=0;i<3;i++) {
            update(i,pos[i],1);
            update(i+3,rot[i],2);
            update(i+6,(*linear)[i],4);
            update(i+9,(*angular)[i],8);
        }
        update(12,rot[3],2);
        if(a.r->isActive()) changes |= 16;
    }
#endif
    a.sampled=true;
    return changes;
}
#ifdef C3D_BULLET
// Opaque 16-byte records. The loader copies at most 256 bytes per nativeRead.
// Leave the first 64 bytes of the 4 KiB scratch to CelerIO. No pointers cross
// module boundaries. Views are bound once, in scene order.
struct View {
    uint16_t body, slot;
    float dx, dy;
    uint32_t wh, source;
    uint32_t previous[4];
    bool drawn;
};
constexpr unsigned maxViews=160;
View views[maxViews];
unsigned viewCount;
int canvasX,canvasY;
float canvasScale;
int rounded(float value) { return int(floorf(value+0.5f)); }
float visibleValue(float v) { return float(int32_t(q(v)))/65536.f; }
int encodeViews(void* scratch) {
    if (!scratch) return -1;
    auto* out=reinterpret_cast<uint32_t*>(static_cast<uint8_t*>(scratch)+64);
    int size=0;
    for(unsigned i=0;i<viewCount;++i) {
        auto& view=views[i];
        Body& a=bodies[view.body];
#ifdef C3D_BOX
        if(view.slot==0xffff && a.b) {
            const auto p=a.b->GetPosition();
            const auto r=visibleValue(a.b->GetAngle());
            const float c=cosf(r),s=sinf(r);
            const int x=canvasX+rounded((100*visibleValue(p.x)+view.dx*c-view.dy*s)*canvasScale);
            const int y=canvasY+rounded((100*visibleValue(p.y)+view.dy*c+view.dx*s)*canvasScale);
            if(x>=1024 || y>=600 || x+int(view.wh&65535)<=0 || y+int(view.wh>>16)<=0) continue;
            out[0]=packed(x,y); out[1]=view.wh; out[2]=view.source; out[3]=0xffff0000u;
        } else
#endif
        if(a.r && view.slot<64) {
            const auto p=nodePosition(a);
            if(fabsf(p.x())>=128 || fabsf(p.z())>=128) return -1;
            const auto rot=a.r->getOrientation();
            const float x=visibleValue(rot.x()),y=visibleValue(rot.y());
            const float z=visibleValue(rot.z()),t=visibleValue(rot.w());
            const float pitch=2*(t*x-y*z);
            const float scale=10430.37835f;
            out[0]=packed(rounded(-visibleValue(p.z())*256),rounded(-visibleValue(p.x())*256));
            out[1]=rounded(visibleValue(p.y())*1000);
            out[2]=packed(rounded(atan2f(2*(x*z+t*y),1-2*(x*x+y*y))*scale),
                          rounded(-asinf(pitch>1?1:pitch< -1?-1:pitch)*scale));
            out[3]=packed(rounded(-atan2f(2*(x*y+t*z),1-2*(x*x+z*z))*scale),view.slot);
            bool same=view.drawn;
            for(int j=0;j<4;j++) {
                if(view.previous[j]!=out[j]) same=false;
                view.previous[j]=out[j];
            }
            if(same) continue;
            view.drawn=true;
        } else return -1;
        out+=4; size+=16;
    }
    return size;
}
#endif
bool pair(const Body& a, const Body& b) {
    if(a.space!=b.space || a.space<0) return false;
    if(exceptions && ignores(&a-bodies,&b-bodies)) return false;
    // Areas observe through their own masks. A static body's mask alone
    // cannot stop a rigid body that ignores the static layer.
    if (a.type==3 || b.type==3)
        return (a.type==3 && (a.mask & b.layer)) || (b.type==3 && (b.mask & a.layer));
    return (a.type==1 && (a.mask & b.layer)) || (b.type==1 && (b.mask & a.layer));
}
// Bullet may combine a transient query shape with a registered collider.
unsigned flagsFor(int index) {
    return unsigned(index)<capacity ? bodies[index].material : 0;
}
float friction(int a,int b,float x,float y) {
    const bool left=flagsFor(a)&1,right=flagsFor(b)&1;
    if(left!=right) return left?x:y;
    return left?(x>y?x:y):(x<y?x:y);
}
float bounce(int a,int b,float x,float y) {
    float total=(flagsFor(a)&2?-x:x)+(flagsFor(b)&2?-y:y);
    return total<0?0:total>1?1:total;
}
#ifdef C3D_BOX
b2World* w2;
// Allocate surface data only for conveyor belts. Keep the static body's
// transform fixed while imposing the tangential speed at the contact.
struct Belt2 { b2Body* body; b2Vec2 linear; float spin; Belt2* next; };
Belt2* belts2;
void surface2(b2Body* body,b2Vec2 v,float spin) {
    auto** link=&belts2;
    while(*link && (*link)->body!=body) link=&(*link)->next;
    if(*link) { auto* dead=*link; *link=dead->next; delete dead; }
    if(v.LengthSquared()>0 || spin!=0) belts2=new Belt2{body,v,spin,belts2};
    for(auto* e=body->GetContactList();e;e=e->next) {
        e->contact->SetTangentSpeed(0);
        e->other->SetAwake(true);
    }
}
b2Vec2 beltVelocity(b2Body* body,b2Vec2 point) {
    for(auto* e=belts2;e;e=e->next) if(e->body==body)
        return e->linear+b2Cross(e->spin,point-body->GetPosition());
    return {0,0};
}
struct Filter2 final : b2ContactFilter {
    bool ShouldCollide(b2Fixture* a, b2Fixture* b) override {
        return pair(bodies[a->GetBody()->GetUserData().pointer], bodies[b->GetBody()->GetUserData().pointer]);
    }
};
Filter2 filter2;
struct OneWay final : b2ContactListener {
    void BeginContact(b2Contact* c) override {
        auto* a=c->GetFixtureA(); auto* b=c->GetFixtureB();
        int i=a->GetBody()->GetUserData().pointer,j=b->GetBody()->GetUserData().pointer;
        c->SetFriction(friction(i,j,a->GetFriction(),b->GetFriction()));
        c->SetRestitution(bounce(i,j,a->GetRestitution(),b->GetRestitution()));
    }
    void PreSolve(b2Contact* c, const b2Manifold*) override {
        auto* a=c->GetFixtureA();
        auto* b=c->GetFixtureB();
        if(a->GetType()==b2Shape::e_polygon && b->GetType()==b2Shape::e_polygon &&
                !a->GetBody()->IsBullet() && !b->GetBody()->IsBullet()) {
            b2WorldManifold wm;
            // Adding the skin back to a rounded world-space separation
            // can turn an exact touch into a collision far from the origin.
            wm.Initialize(c->GetManifold(),a->GetBody()->GetTransform(),0,b->GetBody()->GetTransform(),0);
            bool touching=false;
            for(int i=0;i<c->GetManifold()->pointCount;i++) touching|=wm.separations[i]<-1e-6f;
            if(!touching) {c->SetEnabled(false);return;}
        }
        if(belts2 && c->GetManifold()->pointCount) {
            b2WorldManifold wm;
            c->GetWorldManifold(&wm);
            auto dv=beltVelocity(a->GetBody(),wm.points[0])-beltVelocity(b->GetBody(),wm.points[0]);
            c->SetTangentSpeed(b2Dot(dv,b2Cross(wm.normal,1.f)));
        }
        if(!((a->GetUserData().pointer|b->GetUserData().pointer)&0x10000u)) return;
        b2WorldManifold wm;
        c->GetWorldManifold(&wm);
        for(int side=0;side<2;side++) {
            auto* platform=side?b:a;
            auto value=platform->GetUserData().pointer;
            if (!(value&0x10000u)) continue;
            auto* body=platform->GetBody();
            float angle=float(int16_t(value))/4096.f + body->GetAngle();
            b2Vec2 up(sinf(angle),-cosf(angle));
            auto* other=(side?a:b)->GetBody();
            auto v=other->GetLinearVelocityFromWorldPoint(wm.points[0])-
                   body->GetLinearVelocityFromWorldPoint(wm.points[0]);
            if (b2Dot(side?-wm.normal:wm.normal,up)<0.5f || b2Dot(v,up)>0.01f)
                c->SetEnabled(false);
        }
    }
};
OneWay oneWay;
b2Vec2 xy(int i=0) { return {f(i), f(i+1)}; }
#endif
#ifdef C3D_BULLET
btDefaultCollisionConfiguration* config;
btCollisionDispatcher* dispatcher;
btDbvtBroadphase* broad;
btSequentialImpulseConstraintSolver* solver;
btDiscreteDynamicsWorld* w3;
struct Belt3 { btRigidBody* body; btVector3 linear,spin; Belt3* next; };
Belt3* belts3;
// Bullet derives kinematic velocities from transform deltas before the
// pre-tick callback. Apply surface speed afterwards, before the solver.
void driveSurfaces(btDynamicsWorld*,btScalar) {
    for(auto* e=belts3;e;e=e->next) {
        e->body->setLinearVelocity(e->linear);
        e->body->setAngularVelocity(e->spin);
    }
}
void clearBelt(btRigidBody* body) {
    auto** link=&belts3;
    while(*link && (*link)->body!=body) link=&(*link)->next;
    if(*link) { auto* dead=*link; *link=dead->next; delete dead; }
    if(!belts3) w3->setInternalTickCallback(nullptr,nullptr,true);
}
// Vertex streams are consumed by the next shape, never shared by worlds.
btVector3* vertices;
int count, filled;
struct Filter3 final : btOverlapFilterCallback {
    bool needBroadphaseCollision(btBroadphaseProxy* a, btBroadphaseProxy* b) const override {
        return pair(bodies[static_cast<btCollisionObject*>(a->m_clientObject)->getUserIndex()],
                    bodies[static_cast<btCollisionObject*>(b->m_clientObject)->getUserIndex()]);
    }
};
Filter3 filter3;
btVector3 xyz(int i=0) { return {f(i),f(i+1),f(i+2)}; }
btTransform pose() {
    btQuaternion rotation;
    rotation.setEuler(f(4), f(3), f(5));
    return btTransform(rotation,xyz());
}
#endif
#ifdef C3D_BULLET
#ifdef C3D_VEHICLES
#include "vehicle.h"
#endif
void freeShapes(Body& a) {
    for (int i=0;i<a.shape->getNumChildShapes();i++) {
        auto* shape=a.shape->getChildShape(i);
        auto* mesh=shape->getShapeType()==TRIANGLE_MESH_SHAPE_PROXYTYPE?
            static_cast<btBvhTriangleMeshShape*>(shape)->getMeshInterface():nullptr;
        if(shape->getShapeType()==BOX_SHAPE_PROXYTYPE) {
            if(static_cast<ContactSolver*>(solver)->profile==2)
                JoltFace::release(shape->getUserPointer());
            else SlidingFace::release(shape->getUserPointer());
        }
        delete shape;
        delete mesh;
    }
    delete static_cast<btVector3*>(a.shape->getUserPointer());
    delete a.shape;
}
#endif
void erase(Body& a) {
    if(exceptions) clearExceptions(&a-bodies);
#ifdef C3D_BOX
    if (a.b) {
        if(belts2) surface2(a.b,{0,0},0);
        w2->DestroyBody(a.b);
    }
#endif
#ifdef C3D_BULLET
    if (a.r) {
#ifdef C3D_VEHICLES
        releaseCar(a);
#endif
        for (int i=w3->getNumConstraints()-1;i>=0;--i) {
            auto* c=w3->getConstraint(i);
            if (&c->getRigidBodyA()==a.r || &c->getRigidBodyB()==a.r) {
                w3->removeConstraint(c);
                delete c;
            }
        }
        if(belts3) clearBelt(a.r);
        if (a.r->isInWorld()) w3->removeRigidBody(a.r);
        auto* contacts=static_cast<ContactSolver*>(solver);
        if(contacts->profile==1)contacts->removeProxy(a.r->getUserIndex());
        if(contacts->profile==2)
            contacts->released.push_back(a.type==3?a.shape->getUserIndex2():a.r->getUserIndex2());
        delete a.r;
        freeShapes(a);
    }
#endif
    a = {};
}
float hit[7];
#ifdef C3D_INDEXED_MESH
#include "indexed_mesh.h"
#endif
#include "queries.h"
#ifdef C3D_DEFORM
#include "deform.h"
#endif
void reset() {
    clearQueryShape();
#ifdef C3D_DEFORM
    while(fabrics) freeFabric(fabrics->slot);
#endif
#ifdef C3D_BULLET
    viewCount=0;
#endif
    for (auto& a:bodies) if (a.dim) erase(a);
#ifdef C3D_BOX
    delete w2; w2=nullptr;
#endif
#ifdef C3D_BULLET
    delete[] vertices; vertices=nullptr; count=filled=0;
    delete w3; delete solver; delete broad; delete dispatcher; delete config;
#ifdef C3D_VEHICLES
    delete chassisContacts; chassisContacts=nullptr;
#endif
    w3=nullptr; solver=nullptr; broad=nullptr; dispatcher=nullptr; config=nullptr;
#endif
    paused2=paused3=false;
    iterations2=8;iterations3=10;positionSteps=2;contactBias=.2f;
    pendingJoint=0;
    for(auto& v:reg) v=0;
}
#if defined(C3D_JOBS) && defined(__GNUC__)
// Keep construction code compact on the S31. The step and contact loops
// retain the requested optimization level.
#pragma GCC push_options
#pragma GCC optimize ("Os")
#endif
int create(int id, int dim) {
#ifdef C3D_BULLET
    // APP1 can supply the known static compound size in the upper bits.
    // Avoid doubling the child table and leaving large holes in the arena.
    unsigned reserve = unsigned(dim) >> 8;
    if ((dim & 255) == 3 && reserve <= 16384) dim = 3;
#endif
    Body& a=bodies[id];
    if (a.dim || reg[6]<0 || reg[6]>3 || (reg[6]==1 && f(7)<=0)) return 0;
    a.type=reg[6]; // fixed, dynamic, kinematic, sensor
    a.mass=a.type==1?f(7):0;
    a.layer=reg[8]; a.mask=reg[9]; a.material=reg[31]&3;
#ifdef C3D_BOX
    if (dim==2) {
        if (!w2) {
            w2=new b2World({0,9.8f});
            w2->SetContactFilter(&filter2); w2->SetContactListener(&oneWay);
        }
        b2BodyDef def;
        def.type=(a.type==1 || a.type==3)?b2_dynamicBody:a.type==2?b2_kinematicBody:b2_staticBody;
        def.position=xy(); def.angle=f(5);
        def.gravityScale=a.type==3?0:f(10); def.linearDamping=coefficient(11); def.angularDamping=coefficient(12);
        def.bullet=reg[13]; def.fixedRotation=reg[14]; def.allowSleep=reg[15] && a.type!=3;
        def.userData.pointer=id;
        a.b=w2->CreateBody(&def);
        a.dim=2;
        return 1;
    }
#endif
#ifdef C3D_BULLET
    if (dim==3) {
        if (!w3) {
            btDefaultCollisionConstructionInfo info;
            info.m_defaultMaxPersistentManifoldPoolSize=128;
            info.m_defaultMaxCollisionAlgorithmPoolSize=128;
            gCalculateCombinedFrictionCallback=[](const btCollisionObject* a,const btCollisionObject* b) {
                return friction(a->getUserIndex(),b->getUserIndex(),a->getFriction(),b->getFriction());
            };
            gCalculateCombinedRestitutionCallback=[](const btCollisionObject* a,const btCollisionObject* b) {
                return bounce(a->getUserIndex(),b->getUserIndex(),a->getRestitution(),b->getRestitution());
            };
            config=new btDefaultCollisionConfiguration(info);
            dispatcher=new btCollisionDispatcher(config);
            broad=new btDbvtBroadphase;
            broad->getOverlappingPairCache()->setOverlapFilterCallback(&filter3);
            auto* contacts=new ContactSolver(reg[31]>>2);
            contacts->positionSteps=positionSteps;
            contacts->beta=contactBias;
            solver=contacts;
            w3=new DynamicsWorld(dispatcher,broad,solver,config);
            w3->getSolverInfo().m_numIterations=iterations3;
            if((reg[31]>>2)==1) w3->getSolverInfo().m_splitImpulseTurnErp=1;
            w3->setGravity({0,-9.8f,0});
        }
        a.shape=new btCompoundShape(true, a.type == 0 ? reserve : 0);
        a.r=new btRigidBody(a.mass,nullptr,a.shape);
        a.r->setUserIndex(id);
        auto* contacts=static_cast<ContactSolver*>(solver);
        if(contacts->profile==2)a.r->setContactProcessingThreshold(.02f);
        // Areas use the rigid-body slot for the signal mask.
        contacts->addProxy(id,a.type!=0);
        int identity=contacts->createID();
        if(a.type==3)a.shape->setUserIndex2(identity);
        else a.r->setUserIndex2(identity);
        a.r->setWorldTransform(pose());
        a.r->setDamping(coefficient(11),coefficient(12));
        a.r->setFriction(coefficient(16)); a.r->setRestitution(f(17));
        if (a.type==2) a.r->setCollisionFlags(btCollisionObject::CF_KINEMATIC_OBJECT);
        if (a.type==3) {
            a.r->setCollisionFlags(btCollisionObject::CF_NO_CONTACT_RESPONSE|btCollisionObject::CF_STATIC_OBJECT);
            a.r->setUserIndex3(-2); // First update must include the contact threshold.
        }
        if (!reg[15] || a.type==2) a.r->setActivationState(DISABLE_DEACTIVATION);
        if (reg[14]) a.r->setAngularFactor(0.f);
        if (reg[13]) { a.r->setCcdMotionThreshold(0.01f); a.r->setCcdSweptSphereRadius(0.01f); }
        a.r->setFlags(a.r->getFlags()|BT_DISABLE_WORLD_GRAVITY);
        // GodotPhysics3D integrates the applied torque directly. Bullet's implicit
        // gyroscopic correction rotates even an isotropic box through local space.
        if(static_cast<ContactSolver*>(solver)->profile==1)
            a.r->setFlags(a.r->getFlags()&~BT_ENABLE_GYROSCOPIC_FORCE_IMPLICIT_BODY);
        a.r->setGravity(btVector3(coefficient(18),coefficient(19),coefficient(20))*f(10));
        a.dim=3;
        return 1;
    }
#endif
    return 0;
}
int attach(Body& a, int kind, const int32_t *indexed=nullptr) {
    if (f(21)<=0 || (kind==1 && f(22)<=0)) return 0;
#ifdef C3D_BOX
    if (a.b) {
        b2PolygonShape box;
        b2CircleShape ball;
        b2EdgeShape edge;
        b2FixtureDef def;
        if (kind==1) {
            box.SetAsBox(f(21),f(22),xy(),f(5)); def.shape=&box;
        } else if (kind==2) {
            ball.m_radius=f(21); ball.m_p=xy(); def.shape=&ball;
        } else if (kind==6 && xy(25)!=xy(27)) {
            edge.SetTwoSided(xy(25),xy(27)); def.shape=&edge;
        } else if (kind==5 && reg[24]>=3 && reg[24]<=b2_maxPolygonVertices) {
            b2Vec2 points[b2_maxPolygonVertices];
            for(int i=0;i<reg[24];i++) points[i]=xy(25+2*i);
            box.Set(points,reg[24]); def.shape=&box;
        } else return 0;
        if(reg[60]) def.userData.pointer=0x10000u | uint16_t(reg[58]>>4);
        def.userData.pointer|=uint32_t(reg[61])<<17;
        def.isSensor=a.type==3;
        def.density=1; def.friction=coefficient(16); def.restitution=f(17);
        a.b->CreateFixture(&def);
        if (a.mass>0) {
            b2MassData md;
            a.b->ResetMassData();
            a.b->GetMassData(&md);
            // SegmentShape2D has no area. Preserve the requested mass
            // even when all attached fixtures have zero density integral.
            md.I=md.mass>0 ? md.I*a.mass/md.mass : 0;
            md.mass=a.mass;
            a.b->SetMassData(&md);
        }
        return 1;
    }
#endif
#ifdef C3D_BULLET
    if (a.r) {
        btCollisionShape* s;
        if (kind==1 && f(23)>0) s=new btBoxShape(xyz(21));
        else if (kind==2) s=new btSphereShape(f(21));
        else if (kind==3 && f(22)>=0) s=new btCapsuleShape(f(21),f(22));
        else if (kind==4 && f(22)>0) s=new btCylinderShape({f(21),f(22),f(21)});
        else if (kind==5 && count>=4 && filled==count) {
            auto* hull=new btConvexHullShape;
            for(int i=0;i<count;i++) hull->addPoint(vertices[i],false);
            hull->setMargin(reg[59]>0?f(59):0.001f);
            hull->recalcLocalAabb();
            s=hull;
#ifdef C3D_INDEXED_MESH
        } else if(kind==6 && a.type==0 && indexed) {
            s=new IndexedMesh(indexed,a.shape->getNumChildShapes());
            s->setUserIndex2(reg[60]);
#endif
        } else if(kind==6 && a.type==0 && count>=3 && filled==count && count%3==0) {
            auto* mesh=new btTriangleMesh;
            for(int i=0;i<count;i+=3) mesh->addTriangle(vertices[i],vertices[i+1],vertices[i+2]);
            s=new btBvhTriangleMeshShape(mesh,true);
            s->setUserIndex2(reg[60]);
        } else if(kind==7 && a.type==0 && xyz(25).length2()>0) {
            s=new btStaticPlaneShape(xyz(25),f(28));
        } else return 0;
        delete[] vertices; vertices=nullptr; count=filled=0;
        if (a.r->isInWorld()) w3->removeRigidBody(a.r);
        s->setUserIndex(reg[61]);
        a.shape->addChildShape(pose(),s);
        // Let Bullet use its direct convex path and CCD for centered shapes.
        bool centered=a.shape->getNumChildShapes()==1;
        for (int i=0;i<6;i++) centered= centered && !reg[i];
        a.r->setCollisionShape(centered?s:a.shape);
        btVector3 inertia(0,0,0);
        if (a.mass>0) a.r->getCollisionShape()->calculateLocalInertia(a.mass,inertia);
        a.r->setMassProps(a.mass,inertia); a.r->updateInertiaTensor();
        if (a.type==2) a.r->setCollisionFlags(btCollisionObject::CF_KINEMATIC_OBJECT);
        if(a.space>=0) w3->addRigidBody(a.r);
        return 1;
    }
#endif
    return 0;
}
#ifdef C3D_INDEXED_MESH
extern "C" int c3dAttachMesh(unsigned id, const int32_t *data) {
    return id<capacity && attach(bodies[id],6,data);
}
#endif
// Handles belong to the constraint itself. Removal of a body also removes
// the constraint, so a later free can never dereference a stale pointer.
void clearJoint(int dim,int key) {
    if(key<=0) return;
#ifdef C3D_BOX
    if(dim==2 && w2) for(auto* j=w2->GetJointList();j;j=j->GetNext()) {
        if(j->GetUserData().pointer!=uintptr_t(key)) continue;
        j->GetBodyA()->SetAwake(true);
        j->GetBodyB()->SetAwake(true);
        w2->DestroyJoint(j);
        return;
    }
#endif
#ifdef C3D_BULLET
    if(dim==3 && w3) for(int i=w3->getNumConstraints()-1;i>=0;--i) {
        auto* j=w3->getConstraint(i);
        if(j->getUserConstraintId()!=key) continue;
        j->getRigidBodyA().activate(true);
        j->getRigidBodyB().activate(true);
        w3->removeConstraint(j);
        delete j;
        return;
    }
#endif
}
int joint(Body& a, Body& b, int kind) {
    const int key=pendingJoint;
    pendingJoint=0;
    const auto* ext=jointData;
    if (!a.dim || a.dim!=b.dim || &a==&b) return 0;
#ifdef C3D_BOX
    if (a.b) {
        if(key) {a.b->SetAwake(true);b.b->SetAwake(true);}
        if (kind==1) {
            b2RevoluteJointDef d;
            d.Initialize(a.b,b.b,xy());
            if(key) {
                d.localAnchorA=xy(); d.localAnchorB=xy(3);
                d.referenceAngle=ext[0]/1024;
            }
            d.enableLimit=reg[6]; d.lowerAngle=f(7); d.upperAngle=f(8);
            if(key) {d.lowerAngle/=1024;d.upperAngle/=1024;}
            d.enableMotor=reg[9]; d.motorSpeed=f(10); d.maxMotorTorque=f(11);
            d.collideConnected=reg[12];
            d.userData.pointer=key;
            auto* pin=static_cast<b2RevoluteJoint*>(w2->CreateJoint(&d));
            if(key) {
                pin->c3dBias=ext[1];pin->c3dSoftness=ext[2];
                pin->c3dRate=ext[3];pin->c3dMaxBias=ext[4];
            }
        } else if (kind==2) {
            b2DistanceJointDef d;
            d.Initialize(a.b,b.b,xy(),xy(3));
            if(key) {d.localAnchorA=xy(); d.localAnchorB=xy(3);}
            d.minLength=0; d.maxLength=10000;
            d.stiffness=f(7); d.damping=f(8); d.length=f(10);
            d.collideConnected=reg[12];
            d.userData.pointer=key;
            w2->CreateJoint(&d);
        } else if (kind==3) {
            if(key) {
                // The second anchor can spin freely while sliding along A.
                b2WheelJointDef wheel;
                wheel.bodyA=a.b; wheel.bodyB=b.b;
                wheel.localAnchorA=xy(); wheel.localAnchorB=xy(3);
                wheel.localAxisA.Set(ext[0],ext[1]);
                // The tagged wheel uses the unused spring damping slot for groove bias.
                wheel.damping=ext[2];
                wheel.enableLimit=true; wheel.lowerTranslation=0; wheel.upperTranslation=f(8);
                wheel.collideConnected=reg[12];wheel.userData.pointer=key;
                w2->CreateJoint(&wheel);
                return 1;
            }
            b2PrismaticJointDef d;
            d.Initialize(a.b,b.b,xy(),xy(3));
            d.enableLimit=true; d.lowerTranslation=f(7); d.upperTranslation=f(8);
            d.collideConnected=reg[12];
            d.userData.pointer=key;
            w2->CreateJoint(&d);
        } else return 0;
        return 1;
    }
#endif
#ifdef C3D_BULLET
    if(a.r) {
        auto& one=*a.r;
        auto& two=*b.r;
        const auto frame=pose();
        auto localA=one.getWorldTransform().inverse()*frame;
        auto localB=two.getWorldTransform().inverse()*frame;
        if(key) {
            auto offset=[](Body& body) {
                auto* p=static_cast<btVector3*>(body.shape->getUserPointer());
                return p?*p:btVector3(0,0,0);
            };
            localA=frame;
            localA.getOrigin()-=offset(a);
            btQuaternion q;
            q.setEuler(ext[4],ext[3],ext[5]);
            localB=btTransform(q,btVector3(ext[0],ext[1],ext[2])-offset(b));
        }
        btTypedConstraint* joint=nullptr;
        if(kind==1) {
            auto* hinge=new btHingeConstraint(one,two,localA,localB,true);
            if(reg[6]) hinge->setLimit(-f(8),-f(7),f(16),f(15),f(17));
            if(reg[9]) hinge->enableAngularMotor(true,-f(10),f(11));
            if(key) hinge->setParam(BT_CONSTRAINT_ERP,ext[6],5);
            joint=hinge;
        } else if(kind==2 && key && jointProjection>=0) {
            joint=new ChainPin(one,two,localA.getOrigin(),localB.getOrigin(),*w3,int(ext[9]),ext[10]);
        } else if(kind==2) {
            auto* pin=new btPoint2PointConstraint(one,two,localA.getOrigin(),localB.getOrigin());
            if(key) {
                // Bullet builds one velocity RHS. Godot reapplies damping
                // and bias on every solver iteration (a geometric sum).
                float gain=1;
                for(int i=1;i<iterations3;i++) gain=1+(1-ext[7])*gain;
                pin->m_setting.m_tau=ext[6]*gain;
                pin->m_setting.m_damping=ext[7]*gain;
                pin->m_setting.m_impulseClamp=ext[8];
                pin->setParam(BT_CONSTRAINT_ERP,ext[6]*gain);
            }
            joint=pin;
        }
        else if(kind==3) {
            auto* slider=key?new SliderRows(one,two,localA,localB,*w3,jointProjection):
                new btSliderConstraint(one,two,localA,localB,true);
            slider->setLowerLinLimit(f(7)); slider->setUpperLinLimit(f(8));
            slider->setLowerAngLimit(f(13)); slider->setUpperAngLimit(f(14));
            if(key) {
                const float* p=ext+6;
                slider->setSoftnessLimLin(p[2]); slider->setRestitutionLimLin(p[3]); slider->setDampingLimLin(p[4]);
                slider->setSoftnessDirLin(p[5]); slider->setRestitutionDirLin(p[6]); slider->setDampingDirLin(p[7]);
                slider->setSoftnessOrthoLin(p[8]); slider->setRestitutionOrthoLin(p[9]); slider->setDampingOrthoLin(p[10]);
                slider->setSoftnessLimAng(p[13]); slider->setRestitutionLimAng(p[14]); slider->setDampingLimAng(p[15]);
                slider->setSoftnessDirAng(p[16]); slider->setRestitutionDirAng(p[17]); slider->setDampingDirAng(p[18]);
                slider->setSoftnessOrthoAng(p[19]); slider->setRestitutionOrthoAng(p[20]); slider->setDampingOrthoAng(p[21]);
            }
            joint=slider;
        } else if(kind==4) {
            if(key && ext[11]==1024) {
                for(int i=6;i<=10;i++) jointData[i]*=1.f/1024;
            }
            if(key && f(7)>=0.05f) {
                joint=new ConeRows(one,two,localA,localB,ext+6,*w3,jointProjection);
            } else {
                auto* cone=new btConeTwistConstraint(one,two,localA,localB);
                if(key) cone->setLimit(f(7),f(7),f(8),ext[9],ext[8],ext[10]);
                else cone->setLimit(f(7),f(7),f(8));
                joint=cone;
            }
        } else if(kind==5) {
            const bool jolt=key && jointProjection>=0;
            auto* rows=key?new SixRows(one,two,localA,localB,*w3,jointProjection):nullptr;
            auto* dof=rows?rows:new btGeneric6DofSpring2Constraint(one,two,localA,localB);
            for(int axis=0;axis<6;++axis) {
                int i=16+axis*7;
                dof->setLimit(axis,reg[i]?f(i+1):1.f,reg[i]?f(i+2):-1.f);
                if(key) {
                    const float* m=ext+6+axis*5;
                    if(!jolt && axis<3) {
                        rows->softness[axis]=m[4];
                        rows->damping[axis]=ext[36+axis];
                        dof->setParam(BT_CONSTRAINT_STOP_ERP,m[3],axis);
                        continue;
                    }
                    if(!jolt) {
                        rows->angularSoftness[axis-3]=ext[39+(axis-3)*2];
                        rows->angularDamping[axis-3]=ext[40+(axis-3)*2];
                    }
                    dof->enableMotor(axis,m[0]!=0 && (jolt || reg[i]));
                    dof->setTargetVelocity(axis,axis<3?-m[1]:m[1]);
                    dof->setMaxMotorForce(axis,m[2]);
                    dof->setBounce(axis,jolt?0:m[3]);
                    dof->setParam(BT_CONSTRAINT_STOP_ERP,jolt?0:m[4],axis);
                }
                if(key && !jolt) continue;
                dof->enableSpring(axis,reg[i+3]);
                if(reg[i+3]) {
                    dof->setStiffness(axis,f(i+4)); dof->setDamping(axis,f(i+5));
                    dof->setEquilibriumPoint(axis,f(i+6));
                }
            }
            joint=dof;
        }
        if (!joint) return 0;
        if(key) {
            joint->setUserConstraintId(key);
            one.activate(true);two.activate(true);
            if(jointPriority>1) joint->setOverrideNumSolverIterations(
                w3->getSolverInfo().m_numIterations+(jointPriority>32?32:jointPriority)-1);
        }
        w3->addConstraint(joint,!reg[12]);
        return 1;
    }
#endif
    return 0;
}
#if defined(C3D_JOBS) && defined(__GNUC__)
#pragma GCC pop_options
#endif
#ifdef C3D_BULLET
// Sweep each convex child in world coordinates. Ignore contacts behind the
// displacement so an actor can walk parallel to a supporting surface.
int sweep(Body& a,int ignore) {
    const btVector3 motion=xyz();
    if(!a.r || motion.length2()<1e-14f) return 0;
    struct Cast final : btCollisionWorld::ClosestConvexResultCallback {
        Body& from;
        int excluded,local=0;
        Cast(Body& b, const btVector3& delta,int skip):
            ClosestConvexResultCallback(btVector3(0,0,0),delta),from(b),excluded(skip) {}
        bool needsCollision(btBroadphaseProxy* proxy) const override {
            auto* obj=static_cast<btCollisionObject*>(proxy->m_clientObject);
            auto& other=bodies[obj->getUserIndex()];
            return obj->getUserIndex()+1!=excluded && from.space==other.space && &from!=&other && !ignores(&from-bodies,&other-bodies) && other.type!=3 && (from.mask & other.layer);
        }
        btScalar addSingleResult(btCollisionWorld::LocalConvexResult& r,bool world) override {
            const auto normal=world?r.m_hitNormalLocal:
                r.m_hitCollisionObject->getWorldTransform().getBasis()*r.m_hitNormalLocal;
            // A grazing hull can report a tiny inward component which becomes
            // zero in Q16.16. Returning that contact at fraction zero would
            // repeat the same unchanged slide until max_slides, even in free fall.
            btVector3 visible(int32_t(q(normal.x())), int32_t(q(normal.y())), int32_t(q(normal.z())));
            // The projected slide is also rounded to Q16.16 before this
            // cast. Its residual along a unit normal is at most sqrt(3)/2
            // of one unit. Only discount this at an existing contact.
            float tolerance = r.m_hitFraction == 0 ? .87f : 1e-7f * 65536;
            if (visible.dot(m_convexToWorld) >= -tolerance) return m_closestHitFraction;
            const auto* info=r.m_localShapeInfo;
            reg[62]=packed(local,childIndex(r.m_hitCollisionObject,!info?0:info->m_shapePart>=0?info->m_shapePart:info->m_triangleIndex));
            return ClosestConvexResultCallback::addSingleResult(r,world);
        }
    } cb(a,motion,ignore);
    for(int i=0;i<a.shape->getNumChildShapes();++i) {
        auto* child=a.shape->getChildShape(i);
        if (!child->isConvex()) continue;
        auto start=a.r->getWorldTransform()*a.shape->getChildTransform(i);
        auto end=start;
        end.getOrigin()+=motion;
        cb.local=child->getUserIndex();
        w3->convexSweepTest(static_cast<btConvexShape*>(child),start,end,cb);
    }
    if (!cb.hasHit()) return 0;
    for(int i=0;i<3;i++) {
        hit[i]=cb.m_hitPointWorld[i];
        hit[i+3]=cb.m_hitNormalWorld[i];
    }
    hit[6]=cb.m_closestHitFraction;
    return cb.m_hitCollisionObject->getUserIndex()+1;
}
#endif

}
#ifdef C3D_BULLET
bool c3dProbeGridBox(const btCompoundShape&, int, const btTransform&, const btVector3&, const btVector3&);
// A positive sensor number asks only for a witness. Zero requests all
// fields of the nearest hit. Both return the 1-based body slot or zero.
extern "C" int c3dRayProbe(const int32_t *points, int32_t mask, int flags, int sensor) {
    for (int i = 0; i < 6; ++i) reg[i] = points[i];
    reg[6] = mask;
    reg[7] = -1;
    reg[8] = flags;
    reg[18] = 0; // APP1 space, also used for gravity.x between queries.
    if (!sensor || (flags & 4) || !w3) {
        reg[16] = 0;
        query(3, -1, 1);
        return selectHit(0);
    }
    static Ray3::Witness hints[32];
    auto& hint = hints[sensor % 32];
    int id = hint.body - 1;
    auto from = xyz(), to = xyz(3);
    numResults = 0;
    if (from == to) {
        hint = {};
    } else if (id < 0 || !accepts(id) || bodies[id].type || !bodies[id].r || !bodies[id].shape ||
               !c3dProbeGridBox(*bodies[id].shape, hint.child, bodies[id].r->getWorldTransform(), from, to)) {
        hint = {};
        Ray3 ray;
        ray.witness = &hint;
        ray.m_flags |= btTriangleRaycastCallback::kF_KeepUnflippedNormal;
        w3->rayTest(from, to, ray);
    }
    for (auto& bits : exclusions) bits = 0;
    return hint.body;
}
// Narrow the set of APP1 monitors to visit without changing manifold
// ordering or filtering. Include both endpoints even before checking depth.
extern "C" void c3dContactCandidates(unsigned *bits, unsigned count) {
    if (!dispatcher) return;
    for (int i = 0; i < dispatcher->getNumManifolds(); ++i) {
        auto *m = dispatcher->getManifoldByIndexInternal(i);
        if (!m->getNumContacts()) continue;
        auto flag = [&](const btCollisionObject *obj) {
            unsigned slot = obj->getUserIndex();
            if (slot < count) bits[slot / 32] |= 1u << (slot % 32);
        };
        flag(m->getBody0());
        flag(m->getBody1());
    }
}
extern "C" void c3dSetPoseF(int slot, float px, float py, float pz, float rx, float ry, float rz) {
    if (unsigned(slot) >= capacity) return;
    Body &a = bodies[slot];
    if (!a.r) return;
    btQuaternion rot;
    rot.setEuler(ry, rx, rz);
    btTransform t(rot, btVector3(px, py, pz));
    auto *offset = static_cast<btVector3 *>(a.shape->getUserPointer());
    if (offset) t.getOrigin() += t.getBasis() * (*offset);
    a.r->setCenterOfMassTransform(t);
    if (a.r->isInWorld()) w3->updateSingleAabb(a.r);
}
extern "C" void c3dSetVelF(int slot, float vx, float vy, float vz, float wx, float wy, float wz) {
    if (unsigned(slot) >= capacity) return;
    Body &a = bodies[slot];
    if (!a.r) return;
    a.r->setLinearVelocity(btVector3(vx, vy, vz) * a.r->getLinearFactor());
    a.r->setAngularVelocity(btVector3(wx, wy, wz) * a.r->getAngularFactor());
}
extern "C" int c3dSweepF(int slot, float mx, float my, float mz, int ignore, float outNormal[3], float *outFrac) {
    if (unsigned(slot) >= capacity || !bodies[slot].r) return 0;
    reg[0] = int32_t(q(mx));
    reg[1] = int32_t(q(my));
    reg[2] = int32_t(q(mz));
    int h = sweep(bodies[slot], ignore);
    if (h) {
        outNormal[0] = hit[3];
        outNormal[1] = hit[4];
        outNormal[2] = hit[5];
        *outFrac = hit[6];
    }
    return h;
}
extern "C" uint32_t c3dSampleF(int slot, float outPos[3], float outQuat[4], float outVel[3], float outAng[3]) {
    if (unsigned(slot) >= capacity) return 0;
    Body &a = bodies[slot];
    uint32_t dirty = snapshot(a);
    constexpr float inv = 1.f / 65536.f;
    if (dirty & 1) for (int i = 0; i < 3; ++i) outPos[i] = float(int32_t(a.sample[i])) * inv;
    if (dirty & 2) {
        for (int i = 0; i < 3; ++i) outQuat[i] = float(int32_t(a.sample[3 + i])) * inv;
        outQuat[3] = float(int32_t(a.sample[12])) * inv;
    }
    if (dirty & 4) for (int i = 0; i < 3; ++i) outVel[i] = float(int32_t(a.sample[6 + i])) * inv;
    if (dirty & 8) for (int i = 0; i < 3; ++i) outAng[i] = float(int32_t(a.sample[9 + i])) * inv;
    return dirty;
}
// APP1 only, after attaching a static GridMap box. Shape index 1 stays
// available to the regular query callbacks. Index 2 describes the cells.
extern "C" void c3dTagGridBox(unsigned id, int cuts) {
    if (id >= capacity || bodies[id].type != 0) return;
    auto* compound = bodies[id].shape;
    if (!compound || !compound->getNumChildShapes()) return;
    auto* child = compound->getChildShape(compound->getNumChildShapes() - 1);
    if (child->getShapeType() == BOX_SHAPE_PROXYTYPE) child->setUserIndex2(cuts);
}
#endif
#if defined(C3D_BULLET) && defined(C3D_CLRN)
// AOT-only hook called immediately after creating a convex child. The
// compound retains its own user pointer for the centre of mass.
extern "C" void c3dIndexHull(unsigned id, const uint16_t* table) {
    if (id >= capacity || !table) return;
    auto* compound = bodies[id].shape;
    if (!compound || !compound->getNumChildShapes()) return;
    auto* child = compound->getChildShape(compound->getNumChildShapes() - 1);
    if (child->getShapeType() == CONVEX_HULL_SHAPE_PROXYTYPE &&
        static_cast<btConvexHullShape*>(child)->getNumPoints() == table[0])
        child->setUserPointer(const_cast<uint16_t*>(table));
}
#endif
#ifdef C3D_JOBS
bool mixedWorld() { return w2 && w3 && !paused2 && !paused3; }
void stepBox(float dt) {
    Measure timer(0);
    uintptr_t p=uintptr_t(&timer);
    metrics[10]=(p>=0x2e000000u && p<0x2e008000u);
    w2->Step(dt,iterations2,3);
}
void stepBullet(float dt,CelerIO* io) {
    Measure timer(1);
    contactIO=io;
    w3->stepSimulation(dt,0);
    contactIO=nullptr;
}
#endif
// One positive word instead of three calls across CLRN for the common case.
// Keep the full registers for large shape indices, including the -1 sentinel.
static uint32_t contactWord(unsigned other) {
    static_assert(capacity < 2048);
    const unsigned shapes = reg[62], points = reg[63];
    if ((shapes & 0xff00ff00u) || points > 15) return 0x80000000u | other;
    return other | ((shapes & 255) << 11) | ((shapes >> 16) << 19) | (points << 27);
}

#include "statistics.h"
uint32_t dispatch(int32_t command, int32_t arg, void* scratch) {
    unsigned id=uint32_t(command)>>8;
    int op=command&255;
    if (id>=capacity) return 0;
#ifdef C3D_DEFORM
    if((op>=170 && op<=181) || op==188 || op==189) return fabricCommand(id,op,arg);
#endif
#ifdef C3D_BULLET
    if (op==251) {
        if (arg>=0) { optimizeContacts=arg!=0; fastRows=0; }
        return fastRows;
    }
#endif
#if defined(C3D_JOBS) || defined(C3D_PROFILE_STEPS)
    if (op==252) {
        if(arg==-1) { for(auto& counter:metrics) counter=0; return 1; }
        return unsigned(arg)<12 ? metrics[arg]:0;
    }
#endif
    if (op>=32 && op<96) {
        unsigned i=op-32;
        if(i<21) extraBits[i]=id==2?12:id==1?8:0;
        reg[i]=arg;
        return 1;
    }
    if (!op) { reset(); return 1; }
    if (op==1) {
        if (arg<1) return 0;
        float dt=1.f/arg;
#ifdef C3D_BOX
        if (w2 && !paused2) w2->Step(dt,iterations2,3);
#endif
#ifdef C3D_BULLET
        if (w3 && !paused3) w3->stepSimulation(dt,0);
#endif
        return 1;
    }
    if (op==182) {
        for(int i=0;i<45;i++) jointData[i]=f(i);
        pendingJoint=arg; jointPriority=reg[46];jointProjection=f(47)-1;return 1;
    }
    if (op==183) { clearJoint(id,arg); return 1; }
    if (op==184) {
        if(id==2) paused2=!arg;
        else if(id==3) paused3=!arg;
        else return 0;
        return 1;
    }
    if(op==186) return processInfo(id,arg);
    if(op==248) {
        if(arg<0 || arg>1024)return 0;
        positionSteps=arg;
        contactBias=coefficient(0);
        return 1;
    }
    if(op==187) {
        if(arg<1 || arg>1024) return 0;
        if(id==2) iterations2=arg;
        if(id==3) {
            iterations3=arg;
#ifdef C3D_BULLET
            if(w3) w3->getSolverInfo().m_numIterations=arg;
#endif
        }
        return 1;
    }
    if (op==3) return create(id,arg);
    if (op==125) { exclusions[id>>5]|=1u<<(id&31); return 1; }
#ifdef C3D_BOX
    if(op==190) return compareShapes();
#endif
    if (op==191 || op==192) return queryShape(id,arg,op==191);
    if (op==126) return query(arg,reg[9],reg[17]);
    if (op==127) return selectHit(arg);
    if (op==128) return hitShape;
    if (op==129) return hitFace;
    if (op==145) return reg[59];
    if (op==10) { query(arg,-1,1); return selectHit(0); }
    if (op==14 && unsigned(arg)<7) return q(hit[arg]);
    Body& a=bodies[id];
    if(op==185) {
        if(!a.dim || arg< -1 || arg>32767) return 0;
        if(a.space==arg) return 1;
        a.space=arg;
#ifdef C3D_BOX
        if(a.b) {
            a.b->SetEnabled(false);
            if(arg>=0) a.b->SetEnabled(true);
        }
#endif
#ifdef C3D_BULLET
        if(a.r) {
            if(a.r->isInWorld()) w3->removeRigidBody(a.r);
            if(arg>=0 && a.shape->getNumChildShapes()) w3->addRigidBody(a.r);
        }
#endif
        return 1;
    }
    if (op==11 && unsigned(reg[63])<capacity) return joint(a,bodies[reg[63]],arg);
#ifdef C3D_BULLET
    if(op==109) return encodeViews(scratch);
    if(op==108) {
        canvasX=reg[0]; canvasY=reg[1]; canvasScale=f(2);
        return canvasScale>0;
    }
    if(op==106 || op==107) {
        if(viewCount>=maxViews || (op==106 ? (a.dim!=3 || unsigned(arg)>=64) : a.dim!=2)) return 0;
        View& view=views[viewCount++];
        view.body=id; view.slot=op==106?arg:0xffff;
        view.dx=f(0); view.dy=f(1); view.wh=reg[2]; view.source=arg; view.drawn=false;
        return 1;
    }
#endif
    if (!a.dim) return 0;
    // Contact data lives in staging registers until the next selection.
    if (op==143 && unsigned(arg)<18) return reg[40+arg];
#ifdef C3D_VEHICLES
    if (a.r && op>=150 && op<=162) return wheelCommand(a,op,arg);
#endif
    if (op==131) return reg[62];
    if (op==132) return reg[63];
#ifdef C3D_BULLET
    if (op==103 && a.r && arg>=3 && arg<=4096) {
        delete[] vertices;
        vertices=new btVector3[arg]; count=arg; filled=0;
        return 1;
    }
    if(op==104 && a.r && filled<count) { vertices[filled++]=xyz(25); return 1; }
#endif
    if (op==102) return snapshot(a);
    if (op>=112 && op<=124) return a.sample[op-112];
    if (op==5 || op==6 || op==101) a.sampled=false;
    if (op==4) return attach(a,arg);
    if (op==96 || op==134) {
        if(op==96) { a.layer=reg[8]; a.mask=reg[9]; }
        else {
            if(!arg || arg>int(capacity) || arg< -int(capacity)) return 0;
            const int other=arg<0?-arg-1:arg-1;
            if( bodies[other].dim!=a.dim || other==int(id)) return 0;
            clearExceptions(id,other);
            if(arg>0) exceptions=new Exception{int(id),other,exceptions};
        }
#ifdef C3D_BOX
        if(a.b) for(auto* fixture=a.b->GetFixtureList();fixture;fixture=fixture->GetNext())
            fixture->Refilter();
#endif
#ifdef C3D_BULLET
        if(a.r && a.r->isInWorld()) {
            w3->removeRigidBody(a.r);
            w3->addRigidBody(a.r);
        }
#endif
        return 1;
    }
    if (op==9) { erase(a); return 1; }
#ifdef C3D_BOX
    if (a.b) {
        auto* b=a.b;
        switch(op) {
        case 144:
            while(auto* fixture=b->GetFixtureList()) b->DestroyFixture(fixture);
            b->SetAwake(true);
            return 1;
        case 141:
            a.material=arg;
            for(auto* fixture=b->GetFixtureList();fixture;fixture=fixture->GetNext()) {
                fixture->SetFriction(coefficient(16)); fixture->SetRestitution(f(17));
            }
            for(auto* e=b->GetContactList();e;e=e->next) {
                oneWay.BeginContact(e->contact);
            }
            break;
        case 133: {
            b->SetFixedRotation(arg&2);
            b->SetBullet(arg&4);
            if(a.type!=1 || !b->GetFixtureList()) return 1;
            b->ResetMassData();
            b2MassData md; b->GetMassData(&md);
            float inertia=md.mass>0 ? (md.I-md.mass*md.center.LengthSquared())*a.mass/md.mass : 0;
            if(arg&1) md.center=xy();
            md.mass=a.mass;
            if(f(3)>0) inertia=f(3);
            md.I=((arg&2) || inertia<=0)?0:inertia+a.mass*md.center.LengthSquared();
            b->SetMassData(&md);
            return 1;
        }
        case 135: return q(b->GetLocalCenter().x);
        case 136: return q(b->GetLocalCenter().y);
        case 138: return q(b->GetInertia()-b->GetMass()*b->GetLocalCenter().LengthSquared());
        case 2: w2->SetGravity({coefficient(18),coefficient(19)}); break;
        case 105: {
            // A local field can change direction, not just gravity scale.
            const auto delta = xy() - b->GetGravityScale()*w2->GetGravity();
            b->ApplyForceToCenter(b->GetMass()*delta, arg!=0);
            b->SetLinearDamping(f(3)); b->SetAngularDamping(f(4));
            break;
        }
        case 97: b->SetGravityScale(f(10)); b->SetAwake(true); break;
        case 98: b->SetAwake(!arg); break;
        case 99: b->SetSleepingAllowed(arg); break;
        case 100: b->SetEnabled(arg); break;
        case 101: {
            if (f(7)<=0) return 0;
            a.type=reg[6]; a.mass=a.type==1?f(7):0;
            b->SetType(a.type==1?b2_dynamicBody:a.type==2?b2_kinematicBody:b2_staticBody);
            if (a.type==1 && b->GetFixtureList()) {
                b2MassData md;
                b->GetMassData(&md);
                md.I=md.mass>0 ? md.I*a.mass/md.mass : 0;
                md.mass=a.mass;
                b->SetMassData(&md);
            }
            break;
        }
        case 147:
            if(a.type!=0) return 0;
            surface2(b,xy(),f(5)); break;
        case 5: b->SetLinearVelocity(xy()); b->SetAngularVelocity(f(5)); break;
        case 6: b->SetTransform(xy(), f(5)); break;
        case 7: b->ApplyLinearImpulseToCenter(xy(), true); break;
        case 8: b->ApplyForceToCenter(xy(), true); break;
        case 12: b->ApplyTorque(f(5),true); break;
        case 13: b->ApplyAngularImpulse(f(5),true); break;
        case 16: case 17: return q(b->GetPosition()(op-16));
        case 21: return q(b->GetAngle());
        case 22: case 23: return q(b->GetLinearVelocity()(op-22));
        case 27: return q(b->GetAngularVelocity());
        case 28: return b->IsAwake();
        case 142: {
            int points=0;
            for(auto* e=b->GetContactList();e;e=e->next) {
                auto* c=e->contact;
                if(!c->IsEnabled() || !c->IsTouching()) continue;
                auto* manifold=c->GetManifold();
                int i=arg-points;
                points+=manifold->pointCount;
                if(i<0 || arg>=points) continue;
                auto* x=c->GetFixtureA();
                auto* y=c->GetFixtureB();
                bool first=x->GetBody()==b;
                reg[62]=packed(shape2(first?x:y),shape2(first?y:x));
                b2WorldManifold wm; c->GetWorldManifold(&wm);
                const auto n=(first?-1.f:1.f)*wm.normal;
                const auto p=wm.points[i]+0.5f*wm.separations[i]*n;
                const auto other=wm.points[i]-0.5f*wm.separations[i]*n;
                const auto& cp=manifold->points[i];
                const auto impulse=cp.normalImpulse*n+cp.tangentImpulse*b2Cross(n,1.f);
                const b2Vec2 v[]={p,other,n,impulse,b->GetLinearVelocityFromWorldPoint(p),
                    e->other->GetLinearVelocityFromWorldPoint(other)};
                for(int k=0;k<6;k++) { reg[40+3*k]=q(v[k].x); reg[41+3*k]=q(v[k].y); }
                return e->other->GetUserData().pointer+1;
            }
            return arg<0?points:0;
        }
        case 29: case 130: case 146: {
            for(auto* e=b->GetContactList();e;e=e->next) {
                auto* c=e->contact;
                if(!c->IsEnabled() || !c->IsTouching() || arg--!=0) continue;
                if(op!=29) {
                    auto* x=c->GetFixtureA();
                    auto* y=c->GetFixtureB();
                    const bool first=x->GetBody()==b;
                    reg[62]=packed(shape2(first?x:y),shape2(first?y:x));
                    reg[63]=c->GetManifold()->pointCount;
                }
                const unsigned other=e->other->GetUserData().pointer+1;
                return op==146 ? contactWord(other) : other;
            }
            return 0;
        }
        default: return 0;
        }
        return 1;
    }
#endif
#ifdef C3D_BULLET
    if (a.r) {
        auto* b=a.r;
        switch(op) {
        case 249:
            if (a.type != 0 || !a.shape) return 0;
            grid_tree::finish(a.shape);
            return 1;
        case 250:
            // APP1 static Area3D signal guards. Set once, before attaching
            // shapes. This mask never participates in ray or shape queries.
            if(a.type!=3 || b->isInWorld() || a.shape->getNumChildShapes()) return 0;
            b->setUserIndex2(arg);
            return 1;
        case 144: {
            // Keep constraints, velocities, RIDs and the rendered origin.
            auto t=b->getWorldTransform();
            t.setOrigin(nodePosition(a));
            if(b->isInWorld()) w3->removeRigidBody(b);
            int identity=a.shape->getUserIndex2();
            freeShapes(a);
#ifdef C3D_VEHICLES
            if(auto* car=static_cast<ChassisVelocity*>(b->getUserPointer()))
                car->edgeContacts=false;
#endif
            a.shape=new btCompoundShape;
            a.shape->setUserIndex2(identity);
            b->setCollisionShape(a.shape);
            b->setCenterOfMassTransform(t);
            // An empty compound has an inverted AABB. The next shape reattaches it.
            b->activate(true);
            return 1;
        }
        case 141:
            a.material=arg;
            b->setFriction(coefficient(16)); b->setRestitution(f(17));
            if(b->isInWorld()) {
                w3->removeRigidBody(b);
                w3->addRigidBody(b);
            }
            break;
        case 133: {
            const auto desired=(arg&1)?xyz():btVector3(0,0,0);
            auto* previous=static_cast<btVector3*>(a.shape->getUserPointer());
            const auto shift=desired-(previous?*previous:btVector3(0,0,0));
            if(!shift.isZero()) {
                const bool added=b->isInWorld();
                if(added) w3->removeRigidBody(b);
                for(int i=0;i<a.shape->getNumChildShapes();i++) {
                    auto t=a.shape->getChildTransform(i);
                    t.getOrigin()-=shift;
                    a.shape->updateChildTransform(i,t,false);
                }
                a.shape->recalculateLocalAabb();
                b->setCollisionShape(a.shape);
                auto t=b->getWorldTransform();
                t.getOrigin()+=t.getBasis()*shift;
                b->setCenterOfMassTransform(t);
                if(previous) *previous=desired;
                else a.shape->setUserPointer(new btVector3(desired));
                if(added) w3->addRigidBody(b);
            }
            btVector3 inertia(0,0,0);
            if(a.mass>0 && a.shape->getNumChildShapes()) {
                if(!(arg&1) || !boxInertia(*a.shape,a.mass,inertia))
                    b->getCollisionShape()->calculateLocalInertia(a.mass,inertia);
                for(int i=0;i<3;i++) if(f(i+3)>0) inertia[i]=f(i+3);
            }
            b->setMassProps(a.mass,inertia);
            if(a.type==2) b->setCollisionFlags(btCollisionObject::CF_KINEMATIC_OBJECT);
            b->updateInertiaTensor();
            const int locks=arg>>3;
            btVector3 linear(1,1,1),angular(1,1,1);
            for(int i=0;i<3;i++) {
                if(locks&(1<<i)) linear[i]=0;
                if((arg&2) || (locks&(8<<i))) angular[i]=0;
            }
            b->setLinearFactor(linear); b->setAngularFactor(angular);
            b->setLinearVelocity(b->getLinearVelocity()*linear);
            b->setAngularVelocity(b->getAngularVelocity()*angular);
            b->setCcdMotionThreshold(arg&4?0.01f:0);
            b->setCcdSweptSphereRadius(arg&4?0.01f:0);
            break;
        }
        case 135: case 136: case 137: {
            auto* offset=static_cast<btVector3*>(a.shape->getUserPointer());
            return offset?q((*offset)[op-135]):0;
        }
        case 138: case 139: case 140: {
            float inverse=b->getInvInertiaDiagLocal()[op-138];
            return inverse?q(1.f/inverse):0;
        }
        case 2: case 97:
            b->setGravity(btVector3(coefficient(18),coefficient(19),coefficient(20))*f(10));
            break;
        case 15: return sweep(a,arg);
        case 105:
            b->setGravity({coefficient(0),coefficient(1),coefficient(2)}); b->setDamping(coefficient(3),coefficient(4));
            if(arg) b->activate(true);
            return 1;
        case 98:
            if (arg) {
                b->setLinearVelocity({0,0,0}); b->setAngularVelocity({0,0,0});
                b->forceActivationState(ISLAND_SLEEPING);
            } else b->forceActivationState(ACTIVE_TAG);
            return 1;
        case 99: b->forceActivationState(arg?ACTIVE_TAG:DISABLE_DEACTIVATION); break;
        case 101: {
            if (f(7)<=0) return 0;
            bool added=b->isInWorld();
            if(added) w3->removeRigidBody(b);
            a.type=reg[6];
            a.mass=a.type==1?f(7):0.f;
            b->setCollisionFlags(b->getCollisionFlags()&~btCollisionObject::CF_KINEMATIC_OBJECT);
            btVector3 inertia(0,0,0);
            if(a.mass>0 && added) b->getCollisionShape()->calculateLocalInertia(a.mass,inertia);
            b->setMassProps(a.mass,inertia);
            if(a.type==2) b->setCollisionFlags(btCollisionObject::CF_KINEMATIC_OBJECT);
            b->updateInertiaTensor();
            if(added) w3->addRigidBody(b);
            break;
        }
        case 147: {
            if(a.type!=0) return 0;
            bool added=b->isInWorld();
            if(added) w3->removeRigidBody(b);
            clearBelt(b);
            const auto v=xyz(),spin=xyz(3);
            if(!v.isZero() || !spin.isZero()) {
                belts3=new Belt3{b,v,spin,belts3};
                w3->setInternalTickCallback(driveSurfaces,nullptr,true);
                b->setCollisionFlags(btCollisionObject::CF_KINEMATIC_OBJECT);
                b->forceActivationState(DISABLE_DEACTIVATION);
            } else {
                b->setCollisionFlags(btCollisionObject::CF_STATIC_OBJECT);
                b->forceActivationState(ISLAND_SLEEPING);
            }
            b->setLinearVelocity(v); b->setAngularVelocity(spin);
            if(added) w3->addRigidBody(b);
            break;
        }
        case 5: b->setLinearVelocity(xyz()*b->getLinearFactor()); b->setAngularVelocity(xyz(3)*b->getAngularFactor()); break;
        case 6: {
            auto t=pose();
            auto* offset=static_cast<btVector3*>(a.shape->getUserPointer());
            if(offset) t.getOrigin()+=t.getBasis()*(*offset);
            b->setCenterOfMassTransform(t);
            // A moved sensor must publish its new bounds before the next
            // query, even if no simulation step has run since the write.
            if(b->isInWorld()) w3->updateSingleAabb(b);
            break;
        }
        case 7: b->applyCentralImpulse(xyz()); break;
        case 8: b->applyCentralForce(xyz()); break;
        case 12: b->applyTorque(xyz(3)); break;
        case 13: b->applyTorqueImpulse(xyz(3)); break;
        case 16: case 17: case 18: return q(nodePosition(a)[op-16]);
        case 19: case 20: case 21: case 30: {
            auto rot=b->getOrientation();
            return q(rot[op==30?3:op-19]);
        }
        case 22: case 23: case 24: return q(b->getLinearVelocity()[op-22]);
        case 25: case 26: case 27: return q(b->getAngularVelocity()[op-25]);
        case 28: return b->isActive();
        case 142: {
            int points=0;
            for(int i=0;i<dispatcher->getNumManifolds();i++) {
                auto* m=dispatcher->getManifoldByIndexInternal(i);
                bool first=m->getBody0()==b;
                if(!first && m->getBody1()!=b) continue;
                auto* other=btRigidBody::upcast(first?m->getBody1():m->getBody0());
                if(!other || !other->hasContactResponse()) continue;
                for(int j=0;j<m->getNumContacts();j++) {
                    auto& cp=m->getContactPoint(j);
                    if(cp.getDistance()>0 || points++!=arg) continue;
                    int a0=childIndex(m->getBody0(),cp.m_index0);
                    int a1=childIndex(m->getBody1(),cp.m_index1);
                    reg[62]=packed(first?a0:a1,first?a1:a0);
                    const auto p=first?cp.getPositionWorldOnA():cp.getPositionWorldOnB();
                    const auto r=first?cp.getPositionWorldOnB():cp.getPositionWorldOnA();
                    const auto n=first?cp.m_normalWorldOnB:-cp.m_normalWorldOnB;
                    auto impulse=n*cp.getAppliedImpulse();
                    if(cp.m_appliedImpulseLateral1) impulse+=cp.m_lateralFrictionDir1*(first?cp.m_appliedImpulseLateral1:-cp.m_appliedImpulseLateral1);
                    if(cp.m_appliedImpulseLateral2) impulse+=cp.m_lateralFrictionDir2*(first?cp.m_appliedImpulseLateral2:-cp.m_appliedImpulseLateral2);
                    const btVector3 v[]={p,r,n,impulse,b->getVelocityInLocalPoint(p-b->getCenterOfMassPosition()),
                        other->getVelocityInLocalPoint(r-other->getCenterOfMassPosition())};
                    for(int k=0;k<18;k++) reg[40+k]=q(v[k/3][k%3]);
                    return other->getUserIndex()+1;
                }
            }
            return arg<0?points:0;
        }
        case 29: case 130: case 146: {
            for(int i=0;i<dispatcher->getNumManifolds();i++){
                auto* m=dispatcher->getManifoldByIndexInternal(i);
                if (m->getBody0()!=b && m->getBody1()!=b) continue;
                for(int j=0;j<m->getNumContacts();j++) if(m->getContactPoint(j).getDistance()<=0) {
                    if(arg--==0) {
                        const bool first=m->getBody0()==b;
                        if(op!=29) {
                            auto& cp=m->getContactPoint(j);
                            int a0=childIndex(m->getBody0(),cp.m_index0);
                            int a1=childIndex(m->getBody1(),cp.m_index1);
                            reg[62]=packed(first?a0:a1,first?a1:a0);
                            reg[63]=0;
                            for(int k=j;k<m->getNumContacts();k++)
                                if(m->getContactPoint(k).getDistance()<=0) ++reg[63];
                        }
                        const unsigned other=(first?m->getBody1():m->getBody0())->getUserIndex()+1;
                        return op==146 ? contactWord(other) : other;
                    }
                    break;
                }
            }
            return 0;
        }
        default: return 0;
        }
        b->activate(true);
        return 1;
    }
#endif
    return 0;
}
#ifndef C3D_CLRN
extern "C" uint32_t core_world(void* scratch, int32_t op, int32_t arg) { return dispatch(op,arg,scratch); }
#endif
