#pragma once

// Diagnostic counters are private to this CLRN module. Read them only
// after the jobs have joined. Keep cycle deltas unsigned across wrap.
#if defined(C3D_JOBS) || defined(C3D_PROFILE_STEPS)
static uint32_t metrics[12];
static uint32_t cyclesNow() {
    uint32_t c;
    asm volatile("rdcycle %0":"=r"(c)::"memory");
    return c;
}
struct Measure {
    unsigned index;
    uint32_t start;
    explicit Measure(unsigned i): index(i), start(cyclesNow()) {}
    ~Measure() { metrics[index]+=(cyclesNow()-start)/320; }
};
struct MeasuredWorld : btDiscreteDynamicsWorld {
    using btDiscreteDynamicsWorld::btDiscreteDynamicsWorld;
    void performDiscreteCollisionDetection() override {
        Measure timer(2);
        btDiscreteDynamicsWorld::performDiscreteCollisionDetection();
    }
    void solveConstraints(btContactSolverInfo& info) override {
        Measure timer(3);
        btDiscreteDynamicsWorld::solveConstraints(info);
    }
};
#else
using MeasuredWorld=btDiscreteDynamicsWorld;
#endif

#ifdef C3D_JOBS
#include "celer_io.h"
static CelerIO* contactIO;
#endif
static bool optimizeContacts=true;
static unsigned fastRows;

// Specialization of Bullet 3.25's scalar sequential impulse rows. Each run
// owns one dynamic body. The other body is Bullet's zero-velocity sentinel.
// Only the working set for one manifold lives on the stack.
struct alignas(16) ContactRow {
    btVector3 cross, normal, angular;
    btScalar impulse, friction, jac, rhs, cfm, lower;

    bool load(const btSolverConstraint& c, bool sideA, bool vector) {
        auto* r=sideA ? &c.m_relpos1CrossNormal : &c.m_relpos2CrossNormal;
        auto* a=sideA ? &c.m_angularComponentA : &c.m_angularComponentB;
#if defined(__riscv_xespv) && defined(C3D_JOBS)
        static_assert(sizeof(btVector3)==16 && offsetof(btSolverConstraint,m_contactNormal1)==16
                      && offsetof(btSolverConstraint,m_contactNormal2)==48);
        if(vector && !(uintptr_t(r)&15)) {
            register auto* in asm("a1")=r;
            register auto* ang asm("a2")=a;
            register auto* out asm("a0")=this;
            asm volatile(
                "esp.vld.128.ip q0, %0, 16\n"
                "esp.vld.128.ip q1, %0, 16\n"
                "esp.vld.128.ip q2, %1, 16\n"
                "esp.vst.128.ip q0, %2, 16\n"
                "esp.vst.128.ip q1, %2, 16\n"
                "esp.vst.128.ip q2, %2, 16\n"
                : "+&r"(in), "+&r"(ang), "+&r"(out) : : "memory");
        } else
#endif
        {
            vector=false;
            cross=*r;
            normal=sideA ? c.m_contactNormal1 : c.m_contactNormal2;
            angular=*a;
        }
        impulse=c.m_appliedImpulse;
        friction=c.m_friction;
        jac=c.m_jacDiagABInv;
        rhs=c.m_rhs;
        cfm=c.m_cfm;
        lower=c.m_lowerLimit;
        return vector;
    }

    template<bool tangent>
    void solve(btSolverBody& b, btScalar limit=0) {
        btScalar delta=rhs-impulse*cfm;
        delta-=(normal.dot(b.internalGetDeltaLinearVelocity())+
                cross.dot(b.internalGetDeltaAngularVelocity()))*jac;
        const btScalar sum=impulse+delta;
        const btScalar lo=tangent ? -limit : lower;
        if(sum<lo) { delta=lo-impulse; impulse=lo; }
        else if(tangent && sum>limit) { delta=limit-impulse; impulse=limit; }
        else impulse=sum;
        b.internalApplyImpulse(normal*b.internalGetInvMass(),angular,delta);
    }
};

struct ContactBatch {
    btSolverBody* bodies;
    btSolverConstraint *normal,*friction;
    int fixed, first, end, iterations;
    int vectorRows=0;

    int body(int i) const {
        const auto& c=normal[i];
        return c.m_solverBodyIdA==fixed ? c.m_solverBodyIdB : c.m_solverBodyIdA;
    }

    static void run(void* arg) {
        auto& batch=*static_cast<ContactBatch*>(arg);
        ContactRow n[4],f[4];
        bool vector=false;
#if defined(__riscv_xespv) && defined(C3D_JOBS)
        unsigned hart;
        asm volatile("csrr %0, mhartid":"=r"(hart));
        // XespV cannot address LP RAM. Input pools live in the CLRN arena.
        const uintptr_t sp=uintptr_t(n);
        vector=hart==1 && (sp<0x2e000000u || sp>=0x2e008000u) &&
            !((uintptr_t(n)|uintptr_t(f))&15);
#endif
        for(int start=batch.first;start<batch.end;) {
            const int id=batch.body(start);
            int count=0;
            do {
                const int i=start+count;
                const bool sideA=batch.normal[i].m_solverBodyIdA==id;
                batch.vectorRows+=n[count].load(batch.normal[i],sideA,vector);
                batch.vectorRows+=f[count].load(batch.friction[i],sideA,vector);
                ++count;
            } while(start+count<batch.end && batch.body(start+count)==id);
            auto& b=batch.bodies[id];
            for(int k=0;k<batch.iterations;k++) {
                for(int j=0;j<count;j++) n[j].solve<false>(b);
                for(int j=0;j<count;j++) if(n[j].impulse>0)
                    f[j].solve<true>(b,f[j].friction*n[j].impulse);
            }
            for(int j=0;j<count;j++) {
                batch.normal[start+j].m_appliedImpulse=n[j].impulse;
                batch.friction[start+j].m_appliedImpulse=f[j].impulse;
            }
            start+=count;
        }
    }
};
#include "sliding_face.h"
#include "jolt_face.h"
struct ContactSolver : btSequentialImpulseConstraintSolver {
    int profile;
    // Jolt reuses the last freed slot, incrementing its 8-bit generation.
    btAlignedObjectArray<unsigned> released;
    // For small GodotPhysics3D scenes a BVH leaf visits its occupants
    // in insertion order. Each update reinserts one proxy, replacing its
    // old entry with the last one. Track the order without a second BVH.
    struct Visit { short slot, rank, prior; };
    btAlignedObjectArray<Visit> visits;
    int cursor=0, tail=-1, moving=0;
    bool trackRelease=false;
    void addProxy(int slot,bool dynamic) {
        if(profile!=1)return;
        if(tick && dynamic)
            for(int i=0;i<visits.size();i++)visits[i].prior=visits[i].rank;
        if(dynamic)tail=visits.size();
        visits.push_back({short(slot),short(dynamic?moving++:-1),-1});
    }
    void removeProxy(int slot) {
        for(int i=0;i<visits.size();i++)if(visits[i].slot==slot) {
            if(visits[i].rank>=0) {
                trackRelease=true;
                visits[tail].rank=visits[i].rank;
                moving--;
            }
            visits[i]=visits[visits.size()-1];
            visits.pop_back();
            for(int j=0;j<visits.size();j++)if(visits[j].rank==moving-1)tail=j;
            break;
        }
    }
    void visitNext() {
        if(!visits.size())return;
        if(cursor>=visits.size())cursor=0;
        if(visits[cursor].rank>=0) {
            btSwap(visits[cursor].rank,visits[tail].rank);
            tail=cursor;
        }
        cursor++;
    }
    int prior(const btRigidBody* b) const {
        for(int i=0;i<visits.size();i++)if(visits[i].slot==b->getUserIndex())return visits[i].prior;
        return -1;
    }
    int nextBodyID=0;
    int createID() {
        if(profile!=2 || !released.size())return (++nextBodyID)|0x800000;
        unsigned old=released[released.size()-1];
        released.pop_back();
        return (old+0x800000u)&0x7fffffffu;
    }
    unsigned tick=0;
    void prepareSolve(int,int) override { ++tick; visitNext(); steps.resizeNoInitialize(0); corrections.resizeNoInitialize(0); }
    // Track exclusions and bodies solved by an entire support island.
    struct Slots {
        uint32_t bits[32]={};
        bool has(const btCollisionObject* object) const {
            unsigned id=object->getUserIndex();
            return id<1024 && (bits[id>>5] & (1u<<(id&31)));
        }
        bool mark(const btCollisionObject* object) {
            unsigned id=object->getUserIndex();
            if(id>=1024) return true;
            uint32_t mask=1u<<(id&31);
            bool set=bits[id>>5]&mask;
            bits[id>>5]|=mask;
            return set;
        }
    };
    Slots blocked;
    void excludeShared(btPersistentManifold** list,int count) {
        Slots seen;
        for(int i=0;i<count;i++) {
            if(!list[i]->getNumContacts()) continue;
            auto* a=list[i]->getBody0();
            auto* b=list[i]->getBody1();
            if(!a->isStaticObject() && seen.mark(a)) blocked.mark(a);
            if(!b->isStaticObject() && seen.mark(b)) blocked.mark(b);
        }
    }
    explicit ContactSolver(int mode=0):profile(mode) {}
    // A rotation-locked box can be supported by several surfaces at once.
    // Resolve the normal components of the predicted velocity before
    // choosing a Coulomb direction. Otherwise pressing into a wall uses up
    // floor friction, even when both contacts should hold the body still.
    struct Support { btRigidBody* body; btVector3 slip; };
    btAlignedObjectArray<Support> supports;
    void collectSupports(btPersistentManifold** list,int count,btScalar dt) {
        for(int i=0;i<count;i++) {
            auto* manifold=list[i];
            if(!manifold->getNumContacts()) continue;
            auto* a=manifold->getBody0();
            auto* b=manifold->getBody1();
            if(a->isStaticObject()==b->isStaticObject()) continue;
            bool sideA=b->isStaticObject();
            auto* box=btRigidBody::upcast(const_cast<btCollisionObject*>(sideA?a:b));
            if(!box || !box->getInvMass() || box->getAngularFactor().length2()!=0 ||
               a->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE ||
               b->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE) continue;
            auto* deepest=&manifold->getContactPoint(0);
            for(int j=1;j<manifold->getNumContacts();j++) {
                auto& cp=manifold->getContactPoint(j);
                if(cp.getDistance()<deepest->getDistance()) deepest=&cp;
            }
            if(deepest->getDistance()>(profile==1?-1e-6f:0.f)) continue;
            if(box->getUserIndex3()<0) {
                box->setUserIndex3(supports.size());
                supports.push_back({box,box->getLinearVelocity()+box->getTotalForce()*(box->getInvMass()*dt)});
            }
            auto& slip=supports[box->getUserIndex3()].slip;
            auto normal=sideA?deepest->m_normalWorldOnB:-deepest->m_normalWorldOnB;
            slip-=normal*btMin(0.f,slip.dot(normal));
        }
    }
    // A speculative contact near two parallel edges sees the rounded
    // convex cores. Using the face normal here misses a grazing impact.
#if defined(C3D_JOBS) && defined(__GNUC__)
    __attribute__((noinline,optimize("Os")))
#endif
    bool convertRounded(btPersistentManifold& m,const btRigidBody& a,const btRigidBody& b,
                        const btContactSolverInfo& info) {
        using V=btVector3;
        const auto& basis=a.getWorldTransform().getBasis();
        if(m.getNumContacts()!=4 || !(basis==b.getWorldTransform().getBasis())) return false;
        auto point=[&](int i)->btManifoldPoint& { return m.getContactPoint(i&3); };
        const V normal=point(0).m_normalWorldOnB;
        for(int i=0;i<4;i++) {
            if(point(i).getDistance()<=0 || point(i).m_normalWorldOnB!=normal) return false;
        }
        auto& sa=*static_cast<const btBoxShape*>(a.getCollisionShape());
        auto& sb=*static_cast<const btBoxShape*>(b.getCollisionShape());
        V d=basis.transpose()*(a.getCenterOfMassPosition()-b.getCenterOfMassPosition());
        V spans=sa.getHalfExtentsWithoutMargin()+sb.getHalfExtentsWithoutMargin();
        for(int i=0;i<3;i++) d[i]-=btClamped(d[i],-spans[i],spans[i]);
        if(d.fuzzyZero()) return false;
        if(d.length()>sa.getMargin()+sb.getMargin()+m.getContactProcessingThreshold()) return true;
        V rounded=basis*d.normalized();
        float cosine=normal.dot(rounded);
        if(cosine>=.999999f || cosine<=0) return false;
        // Start with both endpoints of the incident edge. Preserve winding
        // so sequential impulses distribute the load across the same edge.
        V axis=normal*cosine-rounded;
        int start=0;
        auto edge=[&](int i){return point(i).getPositionWorldOnA()+point(i+1).getPositionWorldOnA();};
        for(int i=1;i<4;i++) if(axis.dot(edge(i)-edge(start))>0) start=i;
        while(start-->0) {
            auto tmp=point(0);
            for(int i=0;i<3;i++) point(i)=point(i+1);
            point(3)=tmp;
        }
        float depth[4];
        V center(0,0,0);
        for(int i=0;i<4;i++) {
            auto& p=point(i);
            depth[i]=p.getDistance();
            p.m_normalWorldOnB=rounded;
            float gap=depth[i]/cosine;
            p.setDistance(gap);
            V mid=i<2?p.getPositionWorldOnA()-rounded*(gap*.5f)
                     :p.getPositionWorldOnB()+rounded*(gap*.5f);
            p.m_positionWorldOnA=p.m_positionWorldOnB=mid;
            center+=mid*.25f;
        }
        auto& rows=m_tmpSolverContactConstraintPool;
        int begin=rows.size();
        convertContact(&m,info);
        // Apply shear at the patch centroid, independently of the split
        // between normal impulses. Leave the rows in the shared island.
        for(int k=begin;k<rows.size();k++) {
            auto& row=rows[k];
            auto& p=*static_cast<btManifoldPoint*>(row.m_originalContactPoint);
            auto& friction=m_tmpSolverContactFrictionConstraintPool[row.m_frictionIndex];
            setupFrictionConstraint(friction,p.m_lateralFrictionDir1,row.m_solverBodyIdA,row.m_solverBodyIdB,p,
                center-a.getCenterOfMassPosition(),center-b.getCenterOfMassPosition(),
                m_tmpSolverBodyPool[row.m_solverBodyIdA].m_originalBody,
                m_tmpSolverBodyPool[row.m_solverBodyIdB].m_originalBody,info.m_sor,info);
        }
        for(int i=0;i<4;i++) {
            auto& p=point(i);
            p.m_normalWorldOnB=normal;
            p.m_positionWorldOnA=a.getWorldTransform()*p.m_localPointA;
            p.m_positionWorldOnB=b.getWorldTransform()*p.m_localPointB;
            p.setDistance(depth[i]);
        }
        return true;
    }
    struct Step {btRigidBody* body;btTransform pose;};
    btAlignedObjectArray<Step> steps;
    // Quaternion round-trips perturb the relative tilt of almost parallel
    // faces. Use the same axis-angle update and Gram-Schmidt order as Godot.
#if defined(C3D_CLRN) && defined(__GNUC__)
    __attribute__((optimize("fp-contract=off")))
#endif
    void integratePose(btRigidBody* box,const btTransform& pose,btVector3 v,btVector3 w,float dt,bool loaded=false) {
        using V=btVector3;
        using M=btMatrix3x3;
        float speed=w.length();
        M m=pose.getBasis();
        if(speed>1e-5f) {
            auto unit=[](V v){return SlidingFace::unit(v,true);};
            V n=unit(w);
            // Use the same sine polynomial on host and target. A one-ulp
            // rotation difference can change which corner takes the load.
            float angle=speed*dt;
            float u=angle*angle;
            float s,c;
            if(angle<.78539816f) {
                // Recover the low bits of 1 - angle²/2 in one fused
                // operation before adding the smaller cosine terms.
                float main=1-.5f*u;
                float tail=__builtin_fmaf(-.5f*angle,angle,1-main);
                c=main+(tail+u*u*(1.f/24+u*(-1.f/720+u*(1.f/40320-u/3628800))));
                // Keep the degree-seven minimax for small rotations.
                // Hard impacts need the higher order terms up to pi/4.
                if(angle<.2f)
                    s=angle+angle*u*(-.1666665461f+u*(.00833216076f-.000195152832f*u));
                else {
                    float k=-1.f/6+u*(1.f/120+u*(-1.f/5040+u*(1.f/362880-u/39916800)));
                    // Round the relative correction before scaling by the angle.
                    s=angle+angle*(u*k);
                }
            } else {
                s=btSin(angle);
                c=btCos(angle);
            }
            auto diag=[&](float x){return x*x+c*(1-x*x);};
            M turn(diag(n[0]),n[0]*n[1]*(1-c)-n[2]*s,n[0]*n[2]*(1-c)+n[1]*s,
                   n[1]*n[0]*(1-c)+n[2]*s,diag(n[1]),n[1]*n[2]*(1-c)-n[0]*s,
                   n[2]*n[0]*(1-c)-n[1]*s,n[2]*n[1]*(1-c)+n[0]*s,diag(n[2]));
            m=turn*m;
            V x=unit(m.getColumn(0)),y=m.getColumn(1),z=m.getColumn(2);
            y=unit(y-x*x.dot(y));
            z=unit(z-x*x.dot(z)-y*y.dot(z));
            m=M(x.x(),y.x(),z.x(),x.y(),y.y(),z.y(),x.z(),y.z(),z.z());
        }
        // Combine split impulses before adding to the (possibly large)
        // world origin. Applying two displacements rounds the position twice.
        btTransform next(m,pose.getOrigin()+v*dt);
        auto* shape=static_cast<btBoxShape*>(box->getCollisionShape());
        auto* face=static_cast<SlidingFace*>(shape->getUserPointer());
        if(moving<=128 && face && face->inStack && face->tick==tick) {
            const V size=shape->getHalfExtentsWithMargin();
            if(face->margin<0)face->follow(pose,size,1);
            face->follow(next,size,(face->support>=0)+int(loaded));
        }
        steps.push_back({box,next});
    }
    void integrateColumn(btSolverBody& body,float dt,bool loaded) {
        integratePose(body.m_originalBody,body.m_worldTransform,body.m_linearVelocity+body.m_pushVelocity,
                      body.m_angularVelocity+body.m_turnVelocity,dt,loaded);
        body.m_pushVelocity.setZero();
        body.m_turnVelocity.setZero();
    }
    // Bullet can batch unrelated islands. Group the eligible contacts by
    // island before solving so no body is advanced twice at a fork.
    struct Link {
        btPersistentManifold* pair;
        const btRigidBody *box,*base;
        union {SlidingFace* face; JoltFace* jolt;};
        uint64_t key;
        int island() const {return box->getIslandTag();}
        float friction() const {return pair->getContactPoint(0).m_combinedFriction;}
    };
    btAlignedObjectArray<Link> column,corrections;
    int positionSteps=2;
    float beta=.2f;
    void project() {
        for(int k=0;k<positionSteps && corrections.size();k++)
            for(int i=0;i<corrections.size();i++){
                auto& l=corrections[i];
                l.jolt->project(*const_cast<btRigidBody*>(l.box),*const_cast<btRigidBody*>(l.base),beta);
            }
        corrections.resizeNoInitialize(0);
    }
    btAlignedObjectArray<SlidingFace::Row> rows;
    void solveColumns(btPersistentManifold** list,int count,const btContactSolverInfo& info,Slots& done) {
        using V=btVector3;
        using M=btMatrix3x3;
        using Face=SlidingFace;
        // Preserve the cheap path for batches of independent floor contacts.
        // A surviving support keeps its load across removal of its
        // neighbours, even when it is the only pair left in the batch.
        auto needsPatch=[this](const btCollisionObject* box,const btCollisionObject* base,const btPersistentManifold& m) {
            if(profile==1) {
                auto* shape=box->getCollisionShape();
                if(shape->getShapeType()!=BOX_SHAPE_PROXYTYPE)return false;
                for(auto* f=static_cast<SlidingFace*>(shape->getUserPointer());f;f=f->next)
                    if(f->inStack && f->support==base->getUserIndex2() && f->tick+1==tick)return true;
                return false;
            }
            for(int i=0;i<m.getNumContacts();i++)
                if(m.getContactPoint(i).getDistance()<-.02f)return true;
            auto* shape=box->getCollisionShape();
            if(shape->getShapeType()!=BOX_SHAPE_PROXYTYPE)return false;
            auto* patch=static_cast<JoltFace*>(shape->getUserPointer());
            for(;patch;patch=patch->next)
                if(patch->support==base->getUserIndex2() && patch->tick+1==tick)return true;
            return false;
        };
        Slots seen;
        int firstContact=0;
        for(;firstContact<count;firstContact++){
            auto* m=list[firstContact];
            if(!m->getNumContacts())continue;
            auto* a=m->getBody0();
            auto* b=m->getBody1();
            if(a->isStaticOrKinematicObject())btSwap(a,b);
            if(!b->isStaticOrKinematicObject() || seen.mark(a) ||
               needsPatch(a,b,*m))break;
        }
        if(firstContact==count)return;
        // A rocking column may be supported by an edge or a corner.
        // Jolt still requires its four-point face.
        // Retain a rocking box until its side becomes more vertical than its top.
        // Fixed slopes keep the narrower entry cone.
        const float vertical=profile==1?.70710678f:.9998f;
        // Reuse the scan mask to track boxes carrying another body.
        seen=Slots{};
        Slots invalid=blocked,supported;
        int n=m_tmpSolverBodyPool.size();
        column.resizeNoInitialize(0);
        auto freeBox=[n](const btRigidBody* b) {
            return b->getInvMass() && unsigned(b->getCompanionId())<unsigned(n) &&
                   b->getAngularFactor()==V(1,1,1) && b->getLinearFactor()==V(1,1,1) &&
                   !b->getCcdMotionThreshold() && !b->getUserPointer();
        };
        for(int i=0;i<count;i++) {
            auto* m=list[i];
            if(!m->getNumContacts())continue;
            auto* a=btRigidBody::upcast(m->getBody0());
            auto* b=btRigidBody::upcast(m->getBody1());
            if(a && b && a->getCenterOfMassPosition().y()<b->getCenterOfMassPosition().y())btSwap(a,b);
            auto& p=m->getContactPoint(0);
            if(!a || !b || !freeBox(a) || a->getCenterOfMassPosition().y()<=b->getCenterOfMassPosition().y() ||
               !(freeBox(b) || (b->isStaticObject() && b->getLinearVelocity().fuzzyZero() && b->getAngularVelocity().fuzzyZero())) ||
               a->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE ||
               b->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE ||
               a->getWorldTransform().getBasis()[1][1]<vertical || b->getWorldTransform().getBasis()[1][1]<(profile==1 && b->isStaticObject()?.98f:vertical) ||
               (btFabs(p.m_normalWorldOnB.y())<vertical && (profile==2 || b->isStaticObject())) || p.m_combinedRestitution || !p.m_combinedFriction) {
                invalid.mark(m->getBody0());
                invalid.mark(m->getBody1());
                continue;
            }
            if(profile==2 && m->getNumContacts()!=4) {
                invalid.mark(a);invalid.mark(b);continue;
            }
            if(profile==1 && b->getInvMass())seen.mark(b);
            supported.mark(a);
            Link link={};
            link.pair=m;link.box=a;link.base=b;
            if(profile==2)link.key=JoltFace::key(a,b);
            column.push_back(link);
        }
        if(!column.size())return;
        column.quickSort([this](const Link& a,const Link& b){
            if(a.island()!=b.island())return a.island()<b.island();
            if(profile==2)return a.key<b.key;
            float dy=a.box->getCenterOfMassPosition().y()-b.box->getCenterOfMassPosition().y();
            if(dy!=0)return dy>0;
            return a.base->getUserIndex2()<b.base->getUserIndex2();
        });
        V zero(0,0,0);
        M fixed; fixed.setZero();
        auto motion=[&](const btRigidBody* b)->Face::Motion {
            if(!b->getInvMass())return {0,fixed,zero,zero,zero,zero};
            auto& s=m_tmpSolverBodyPool[b->getCompanionId()];
            return {b->getInvMass(),b->getInvInertiaTensorWorld(),
                    s.m_linearVelocity,s.m_angularVelocity,s.m_pushVelocity,s.m_turnVelocity};
        };
        int end=0;
        for(int first=0;first<column.size();first=end) {
            end=first+1;
            while(end<column.size() && column[first].island()==column[end].island())end++;
            if(end-first<2 && !(profile==1 && column[first].base->getInvMass()) && !needsPatch(column[first].box,column[first].base,*column[first].pair))continue;
            int i=first;
            for(;i<end;i++){
                auto& l=column[i];
                if(invalid.has(l.box) || (l.base->getInvMass() && (invalid.has(l.base) || (profile==2 && !supported.has(l.base)))))break;
            }
            if(i<end)continue;
            for(i=first;i<end;i++){
                auto& l=column[i];
                auto* shape=static_cast<const btBoxShape*>(l.box->getCollisionShape());
                if(profile==2) {
                    l.jolt=JoltFace::find(*shape,l.base->getUserIndex2(),tick);
                    if(!l.jolt->prepare(*l.box,*l.base,motion(l.box),motion(l.base),info.m_timeStep,tick))break;
                } else {
                    auto& pose=l.box->getWorldTransform();
                    auto& base=l.base->getWorldTransform();
                    auto* floor=static_cast<const btBoxShape*>(l.base->getCollisionShape());
                    l.face=Face::acquire(*shape,*l.base,tick);
                    l.face->refresh(pose.getOrigin()-base.getOrigin(),pose.getBasis(),shape->getHalfExtentsWithMargin(),
                                   floor->getHalfExtentsWithMargin(),base.getBasis(),l.base->getInvMass()!=0,true);
                }
            }
            if(i<end) {
                for(int j=first;j<=i;j++)column[j].jolt->support=-1;
                continue;
            }
            auto begin=[&](const btRigidBody* box){
                if(!box->getInvMass() || done.mark(box))return;
                auto& s=m_tmpSolverBodyPool[box->getCompanionId()];
                s.m_linearVelocity+=s.m_externalForceImpulse;
                s.m_angularVelocity+=s.m_externalTorqueImpulse;
                s.m_externalForceImpulse.setZero();
                s.m_externalTorqueImpulse.setZero();
            };
            for(i=first;i<end;i++){
                begin(column[i].box);
                begin(column[i].base);
            }
            if(profile==2){
                for(int k=-1;k<info.m_numIterations;k++)for(i=first;i<end;i++){
                    auto& l=column[i];
                    l.jolt->solve(motion(l.box),motion(l.base),l.friction(),k<0);
                }
                for(i=first;i<end;i++){
                    auto& l=column[i];
                    l.jolt->publish(*l.pair,*l.box,*l.base);
                    for(int j=0;j<4;j++)if(l.pair->getContactPoint(j).getDistance()<-.02f) {
                        corrections.push_back(l);break;
                    }
                }
                continue;
            }
            // If the newest member bridges an upper and a lower component,
            // walk the first neighbour's branch all the way to its end.
            if(end-first>=2 && moving<=128){
                auto& upper=column[first];
                auto& lower=column[first+1];
                if(upper.box==lower.box && end-first>=3 && lower.base->getInvMass() &&
                   lower.base->getUserIndex2()>upper.box->getUserIndex2() &&
                   lower.base->getUserIndex2()>upper.base->getUserIndex2()) {
                    // The top still rests on the old base when the new support
                    // enters. If it closes a triangle, visit its bottom contact
                    // and the floor before returning through the old pair.
                    auto& branch=column[first+2];
                    if(end-first==4 && branch.box==lower.base && branch.base==upper.base &&
                       column[first+3].box==upper.base) {
                        btSwap(upper,branch);
                        btSwap(lower,column[first+3]);
                    }else if(end-first==3 && branch.box==upper.base) {
                        // Two separate supports. Start at the first neighbour
                        // visited in the previous island traversal.
                        int a=prior(upper.base),b=prior(upper.box);
                        if(upper.face->upperFirst || (a>=0 && a<b)) {
                            btSwap(lower,branch);
                            btSwap(upper,lower);
                        }else btSwap(upper,lower);
                    }
                }else if(upper.base==lower.box && lower.base->getInvMass() &&
                   lower.box->getUserIndex2()>upper.box->getUserIndex2() &&
                   lower.box->getUserIndex2()>lower.base->getUserIndex2()) {
                    auto& lowerFirst=lower.face->lowerFirst;
                    if(lowerFirst<0) {
                        int a=prior(lower.base),b=prior(upper.box);
                        lowerFirst=!upper.face->upperFirst && a>=0 && a<b;
                    }
                    int j=first+2;
                    while(j<end && column[j-1].base==column[j].box)j++;
                    // An overlapping broad-phase pair can lead the walk
                    // straight to the base even before it has a witness.
                    if(j==end && !lowerFirst && end-first==3 &&
                       upper.face->overlaps(*column[first+2].face))
                        btSwap(lower,column[first+2]);
                    if(lowerFirst && j==end)
                        for(int j=first+1;j<end;j++)btSwap(column[j-1],column[j]);
                }
            }
            rows.resizeNoInitialize((end-first)*4);
            for(i=first;i<end;i++){
                auto& l=column[i];
                auto& pose=l.box->getWorldTransform();
                auto& base=l.base->getWorldTransform();
                l.face->prepare(&rows[4*(i-first)],motion(l.box),motion(l.base),pose.getOrigin()-base.getOrigin(),
                                pose.getBasis(),base.getBasis(),info.m_timeStep,true);
            }
            for(int k=0;k<info.m_numIterations;k++)for(i=first;i<end;i++){
                auto& l=column[i];
                l.face->solve(&rows[4*(i-first)],motion(l.box),motion(l.base),l.friction(),true);
            }
            for(i=first;i<end;i++){
                auto& l=column[i];
                if(!invalid.mark(l.box))integrateColumn(m_tmpSolverBodyPool[l.box->getCompanionId()],info.m_timeStep,seen.has(l.box));
                if(l.base->getInvMass() && !invalid.mark(l.base))
                    integrateColumn(m_tmpSolverBodyPool[l.base->getCompanionId()],info.m_timeStep,seen.has(l.base));
                l.face->publish(*l.pair,l.pair->getBody0()==l.box,l.box->getWorldTransform(),l.base->getWorldTransform());
            }
        }
    }
    Slots meshPush;
    bool meshCorrection=false;
    bool convertMesh(btPersistentManifold* m,const btContactSolverInfo& info) {
        if(!m->getNumContacts() || !info.m_splitImpulse) return false;
        // Bullet gives the mesh a nonnegative part id, including when it
        // is a child of a compound. A child index alone is not a mesh id.
        const auto& p=m->getContactPoint(0);
        if(p.m_partId0<0 && p.m_partId1<0) return false;
        auto local=info;
        local.m_splitImpulsePenetrationThreshold=0;
        float saved[MANIFOLD_CACHE_SIZE];
        const float slop=profile==1?.01f:.02f;
        for(int j=0;j<m->getNumContacts();++j) {
            auto& point=m->getContactPoint(j);
            saved[j]=point.getDistance();
            // Leave positive gaps intact for speculative contacts.
            if(saved[j]<0) point.setDistance(btMin(0.f,saved[j]+slop));
            if(saved[j]<-slop && info.m_splitImpulseTurnErp!=1) {
                meshPush.mark(p.m_partId0>=0?m->getBody1():m->getBody0());
                meshCorrection=true;
            }
        }
        convertContact(m,local);
        for(int j=0;j<m->getNumContacts();++j) m->getContactPoint(j).setDistance(saved[j]);
        return true;
    }
    btScalar solveGroupCacheFriendlyFinish(btCollisionObject** bodies,int count,
                                          const btContactSolverInfo& info) override {
        // Use the full angular correction at a mesh, especially when an
        // offset chassis is already penetrating at spawn. Do not change
        // angular velocity or the correction for unrelated solver bodies.
        if(meshCorrection && info.m_splitImpulseTurnErp>0) {
            for(int i=0;i<m_tmpSolverBodyPool.size();++i) {
                auto& b=m_tmpSolverBodyPool[i];
                if(b.m_originalBody && meshPush.has(b.m_originalBody))
                    b.m_turnVelocity/=info.m_splitImpulseTurnErp;
            }
        }
        if(meshCorrection) { meshPush={}; meshCorrection=false; }
        return btSequentialImpulseConstraintSolver::solveGroupCacheFriendlyFinish(bodies,count,info);
    }
    void convertContacts(btPersistentManifold** list,int count,const btContactSolverInfo& info) override {
        if(!profile) {
            for(int i=0;i<count;++i)
                if(!convertMesh(list[i],info)) convertContact(list[i],info);
            return;
        }
        Slots done;
        if(count) {
            if(info.m_splitImpulse && (profile==2 || (profile==1 && info.m_splitImpulseTurnErp==1)))
                solveColumns(list,count,info,done);
            if(count>1)excludeShared(list,count);
        }
        bool collected=false;
        for(int i=0;i<count;i++) {
            auto* manifold=list[i];
            auto* a=btRigidBody::upcast(manifold->getBody0());
            auto* b=btRigidBody::upcast(manifold->getBody1());
            if(done.has(manifold->getBody0()) || done.has(manifold->getBody1()))continue;
            if(convertMesh(manifold,info))continue;
            if(!a || !b || !manifold->getNumContacts() ||
               a->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE ||
               b->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE ||
               (!a->getInvMass() && !b->getInvMass())) {
                convertContact(manifold,info);
                continue;
            }
            // A dynamic pair must stay in its island. Its penetration bias is
            // a displacement, never extra rebound velocity.
            if(a->getInvMass() && b->getInvMass()) {
                if(profile==2 && convertRounded(*manifold,*a,*b,info)) continue;
                auto local=info;
                // Reuse the complete normal impulse at fixed dt. Reducing
                // it every tick lets a resting stack sink under gravity.
                local.m_warmstartingFactor=1;
                local.m_splitImpulsePenetrationThreshold=0;
                local.m_erp2=profile==1?.8f:.2f;
                // Godot evaluates bounce before damping. Undo a common
                // factor only when it scales the entire relative velocity.
                float damping=a->getLinearDamping(),scale=1-damping*info.m_timeStep;
                bool bounce=profile==1 && scale>0 && scale<1 && damping==b->getLinearDamping() &&
                    (damping==a->getAngularDamping() || a->getAngularVelocity().fuzzyZero()) &&
                    (damping==b->getAngularDamping() || b->getAngularVelocity().fuzzyZero());
                float depth[MANIFOLD_CACHE_SIZE],restitution[MANIFOLD_CACHE_SIZE];
                auto limit=manifold->getContactProcessingThreshold();
                bool overlap=false;
                for(int j=0;j<manifold->getNumContacts();j++) {
                    auto& p=manifold->getContactPoint(j);
                    depth[j]=p.getDistance();
                    restitution[j]=p.m_combinedRestitution;
                    if(bounce) p.m_combinedRestitution/=scale;
                    if(depth[j]<-1e-6f) {
                        overlap=true;
                        p.setDistance(btMin(0.f,depth[j]+(profile==1?.01f:.02f)));
                    }
                }
                if(profile==1 && !overlap && !a->getCcdMotionThreshold() && !b->getCcdMotionThreshold())
                    manifold->setContactProcessingThreshold(-1e-6f);
                convertContact(manifold,local);
                manifold->setContactProcessingThreshold(limit);
                for(int j=0;j<manifold->getNumContacts();j++) {
                    auto& p=manifold->getContactPoint(j);
                    p.setDistance(depth[j]);
                    p.m_combinedRestitution=restitution[j];
                }
                continue;
            }
            auto* moving=a->isStaticObject()?b:a;
            if(moving->getInvMass() && !blocked.mark(moving) &&
               moving->getCompanionId()>=0 &&
               SlidingFace::slide(m_tmpSolverBodyPool[moving->getCompanionId()],*(moving==a?b:a),
                                  *manifold,info,tick,profile==2)) continue;
            // Skip the extra pass altogether for ordinary freely rotating bodies.
            if(!collected && moving->getAngularFactor().length2()==0) {
                collectSupports(list+i,count-i,info.m_timeStep);
                collected=true;
            }
            const bool locked=moving->getUserIndex3()>=0;
            float depths[MANIFOLD_CACHE_SIZE];
            int flags[MANIFOLD_CACHE_SIZE];
            const auto* support=locked?&supports[moving->getUserIndex3()]:nullptr;
            for(int j=0;j<manifold->getNumContacts();j++) {
                auto& cp=manifold->getContactPoint(j);
                depths[j]=cp.getDistance();
                flags[j]=cp.m_contactPointFlags;
                if(depths[j]<0 && depths[j]>=-(profile==1?.01f:.02f)) cp.setDistance(0);
                if(locked) {
                    auto velocity=support->slip;
                    auto slip=velocity-cp.m_normalWorldOnB*cp.m_normalWorldOnB.dot(velocity);
                    if(slip.length2()>1e-8f) {
                        cp.m_lateralFrictionDir1=slip.normalized();
                        cp.m_contactPointFlags|=BT_CONTACT_FLAG_LATERAL_FRICTION_INITIALIZED;
                    }
                }
            }
            auto threshold=manifold->getContactProcessingThreshold();
            if(profile==1) {
                bool overlap=false;
                for(int j=0;j<manifold->getNumContacts();j++) overlap|=depths[j]<-1e-6f;
                if(!overlap && !moving->getCcdMotionThreshold()) manifold->setContactProcessingThreshold(-1e-6f);
            }
            if(locked) {
                auto local=info;
                local.m_solverMode|=SOLVER_ENABLE_FRICTION_DIRECTION_CACHING;
                convertContact(manifold,local);
            } else if(profile==2) {
                auto local=info;
                local.m_warmstartingFactor=1;
                convertContact(manifold,local);
            } else convertContact(manifold,info);
            manifold->setContactProcessingThreshold(threshold);
            for(int j=0;j<manifold->getNumContacts();j++) {
                auto& cp=manifold->getContactPoint(j);
                cp.setDistance(depths[j]);
                cp.m_contactPointFlags=flags[j];
            }
        }
        for(int i=0;i<supports.size();i++) supports[i].body->setUserIndex3(-1);
        supports.resizeNoInitialize(0);
    }
    bool blockPins=false;
    void convertJoints(btTypedConstraint** joints,int count,const btContactSolverInfo& info) override {
        blocked={};
        for(int i=0;i<count;i++) {
            blocked.mark(&joints[i]->getRigidBodyA());
            blocked.mark(&joints[i]->getRigidBodyB());
        }
        // Bullet's island sort is unstable for joints in the same island.
        if(ChainPin::group.first) for(int i=1;i<count;i++) {
            auto* pin=joints[i];
            if(pin->getUserConstraintType()!=ChainPin::tag) continue;
            int k=i;
            while(k>0 && joints[k-1]->getUserConstraintType()==ChainPin::tag &&
                  joints[k-1]->getUserConstraintId()>pin->getUserConstraintId()) {
                joints[k]=joints[k-1];
                --k;
            }
            joints[k]=pin;
        }
        btSequentialImpulseConstraintSolver::convertJoints(joints,count,info);
        blockPins=false;
        int row=0;
        for(int i=0;i<count;i++) {
            int n=m_tmpConstraintSizesPool[i].m_numConstraintRows;
            if(n && joints[i]->getUserConstraintType()==SixRows::tag)
                static_cast<SixRows*>(joints[i])->relaxAngular(&m_tmpSolverNonContactConstraintPool[row]);
            row+=n;
        }
        if(!ChainPin::group.first) return;
        for(int i=0;i<count;i++) {
            if(joints[i]->getUserConstraintType()!=ChainPin::tag || !joints[i]->isEnabled()) continue;
            auto* pin=static_cast<ChainPin*>(joints[i]);
            if(!pin->prepare()) continue;
            blockPins=true;
            int a=getOrInitSolverBody(pin->getRigidBodyA(),info.m_timeStep);
            int b=getOrInitSolverBody(pin->getRigidBodyB(),info.m_timeStep);
            pin->apply(m_tmpSolverBodyPool[a],m_tmpSolverBodyPool[b],pin->impulse);
        }
    }
    btScalar solveSingleIteration(int iter,btCollisionObject** bodies,int nb,btPersistentManifold** manifolds,int nm,
        btTypedConstraint** joints,int nj,const btContactSolverInfo& info,btIDebugDraw* debug) override {
        auto residual=btSequentialImpulseConstraintSolver::solveSingleIteration(
            iter,bodies,nb,manifolds,nm,joints,nj,info,debug);
        // The block solver runs via Bullet's per-constraint callback and
        // doesn't contribute to the residual of the scalar solver rows.
        return blockPins && iter+1<info.m_numIterations?btMax(residual,1.f):residual;
    }
    // Validate the entire island before touching a velocity. No body can
    // appear in two runs or share a joint with a contact in this batch.
    int partition(int count,btTypedConstraint** joints,int nj,const btContactSolverInfo& info) {
        if(!optimizeContacts || !count || m_fixedBodyId<0 ||
           info.m_solverMode!=(SOLVER_USE_WARMSTARTING|SOLVER_SIMD) ||
           info.m_leastSquaresResidualThreshold!=0 ||
           m_tmpSolverContactFrictionConstraintPool.size()!=count ||
           m_tmpSolverContactRollingFrictionConstraintPool.size() ||
           m_tmpSolverBodyPool.size()>1024) return -1;
        uint32_t seen[32]={};
        int prev=-1, split=0, length=0;
        for(int i=0;i<count;i++) {
            const auto& c=m_tmpSolverContactConstraintPool[i];
            const auto& f=m_tmpSolverContactFrictionConstraintPool[i];
            if(m_orderTmpConstraintPool[i]!=i || m_orderFrictionConstraintPool[i]!=i ||
               f.m_frictionIndex!=i || f.m_solverBodyIdA!=c.m_solverBodyIdA ||
               f.m_solverBodyIdB!=c.m_solverBodyIdB ||
               (c.m_solverBodyIdA==m_fixedBodyId)==(c.m_solverBodyIdB==m_fixedBodyId)) return -1;
            int id=c.m_solverBodyIdA==m_fixedBodyId ? c.m_solverBodyIdB : c.m_solverBodyIdA;
            if(id!=prev) {
                const auto* rb=m_tmpSolverBodyPool[id].m_originalBody;
                if(!rb || rb->isStaticOrKinematicObject()) return -1;
                for(int j=0;j<nj;j++)
                    if(&joints[j]->getRigidBodyA()==rb || &joints[j]->getRigidBodyB()==rb) return -1;
                const unsigned bit=1u<<(id&31);
                if(seen[id>>5]&bit) return -1;
                seen[id>>5]|=bit;
                if(i<=count/2) split=i;
                length=0;
                prev=id;
            }
            if(++length>4) return -1;
        }
        return split;
    }

    btScalar solveGroupCacheFriendlyIterations(btCollisionObject** bodies,int nb,
        btPersistentManifold** manifolds,int nm,btTypedConstraint** joints,int nj,
        const btContactSolverInfo& info,btIDebugDraw* debug) override {
        const int count=m_tmpSolverContactConstraintPool.size();
#if defined(C3D_JOBS) || defined(C3D_PROFILE_STEPS)
        Measure timer(4);
        metrics[5]+=count;
#endif
        const int split=partition(count,joints,nj,info);
        if(split<0) return btSequentialImpulseConstraintSolver::solveGroupCacheFriendlyIterations(
            bodies,nb,manifolds,nm,joints,nj,info,debug);

        solveGroupCacheFriendlySplitImpulseIterations(bodies,nb,manifolds,nm,joints,nj,info,debug);
        if(nj) {
            // Run Bullet's complete joint solver separately. resizeNoInitialize
            // only changes the logical size, preserving the prepared rows.
            m_tmpSolverContactConstraintPool.resizeNoInitialize(0);
            m_tmpSolverContactFrictionConstraintPool.resizeNoInitialize(0);
            btSequentialImpulseConstraintSolver::solveGroupCacheFriendlyIterations(
                bodies,nb,manifolds,nm,joints,nj,info,debug);
            m_tmpSolverContactConstraintPool.resizeNoInitialize(count);
            m_tmpSolverContactFrictionConstraintPool.resizeNoInitialize(count);
        }
        ContactBatch local{&m_tmpSolverBodyPool[0],&m_tmpSolverContactConstraintPool[0],
            &m_tmpSolverContactFrictionConstraintPool[0],m_fixedBodyId,0,count,info.m_numIterations};
        fastRows+=count;
#if defined(C3D_JOBS) || defined(C3D_PROFILE_STEPS)
        metrics[6]+=count;
#endif
#ifdef C3D_JOBS
        ContactBatch other=local;
        other.end=split;
        if(contactIO && split>=12) {
            // Box2D owns the other core until this barrier. No allocation,
            // callbacks or Bullet world operations between fork and join.
            contactIO->joinFrame(contactIO->ctx);
            if(contactIO->forkFrame(contactIO->ctx,ContactBatch::run,&other)) local.first=split;
        }
#endif
        ContactBatch::run(&local);
#ifdef C3D_JOBS
        if(local.first) contactIO->joinFrame(contactIO->ctx);
        metrics[7]+=local.first;
        metrics[9]+=local.vectorRows+other.vectorRows;
#endif
        return 0;
    }
};

struct DynamicsWorld : MeasuredWorld {
    using MeasuredWorld::MeasuredWorld;
    void integrateTransforms(btScalar dt) override {
        auto* contacts=static_cast<ContactSolver*>(getConstraintSolver());
        // Preserve the orientation throughout free fall. A
        // quaternion round trip here changes the next face's warm start.
        if(contacts->trackRelease) {
            contacts->trackRelease=false;
            ContactSolver::Slots busy;
            for(int i=0;i<getNumConstraints();i++) {
                busy.mark(&getConstraint(i)->getRigidBodyA());
                busy.mark(&getConstraint(i)->getRigidBodyB());
            }
            for(int i=0;i<getDispatcher()->getNumManifolds();i++) {
                auto* m=getDispatcher()->getManifoldByIndexInternal(i);
                if(m->getNumContacts()){busy.mark(m->getBody0());busy.mark(m->getBody1());}
            }
            for(int i=0;i<m_nonStaticRigidBodies.size();++i) {
                auto* b=m_nonStaticRigidBodies[i];
                if(!b->isActive() || busy.has(b) || b->getCcdMotionThreshold() ||
                   b->getCollisionShape()->getShapeType()!=BOX_SHAPE_PROXYTYPE)continue;
                for(auto* f=static_cast<SlidingFace*>(b->getCollisionShape()->getUserPointer());f;f=f->next)
                    if(f->tick+1==contacts->tick && f->inStack && f->movingSupport) {
                        contacts->trackRelease=true;
                        // Keep tracking this body without reusing the removed
                        // support's impulses, even if its slot is recycled.
                        f->tick=contacts->tick;
                        f->support=-1;
                        contacts->integratePose(b,b->getWorldTransform(),b->getLinearVelocity(),b->getAngularVelocity(),dt);
                        break;
                    }
            }
        }
        MeasuredWorld::integrateTransforms(dt);
        contacts->project();
        auto& steps=contacts->steps;
        for(int i=0;i<steps.size();i++){
            auto& r=steps[i];
            r.body->getWorldTransform()=r.pose;
            r.body->updateInertiaTensor();
        }
        steps.resizeNoInitialize(0);
    }
};
