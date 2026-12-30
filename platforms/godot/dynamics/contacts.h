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
    int nextBodyID=0;
    int createID() {
        if(profile!=2 || !released.size())return (++nextBodyID)|0x800000;
        unsigned old=released[released.size()-1];
        released.pop_back();
        return (old+0x800000u)&0x7fffffffu;
    }
    unsigned tick=0;
    void prepareSolve(int,int) override { ++tick; steps.resizeNoInitialize(0); corrections.resizeNoInitialize(0); }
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
    void integrateColumn(btSolverBody& body,float dt) {
        using V=btVector3;
        using M=btMatrix3x3;
        V w=body.m_angularVelocity+body.m_turnVelocity;
        float speed=w.length();
        M m=body.m_worldTransform.getBasis();
        if(speed>1e-5f) {
            auto unit=[](V v){return SlidingFace::unit(v,true);};
            V n=unit(w);
            // Keep the same small-angle expansion on host and target
            // near zero, where the last bit determines contact replacement.
            float angle=speed*dt;
            float s=angle<.01f?angle-angle*angle*angle/6:btSin(angle);
            float c=angle<.01f?1-angle*angle*.5f:btCos(angle);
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
        V x=body.m_worldTransform.getOrigin()+(body.m_linearVelocity+body.m_pushVelocity)*dt;
        steps.push_back({body.m_originalBody,btTransform(m,x)});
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
            if(profile!=2)return false;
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
               a->getWorldTransform().getBasis()[1][1]<.9998f || b->getWorldTransform().getBasis()[1][1]<.9998f ||
               btFabs(p.m_normalWorldOnB.y())<.9998f || p.m_combinedRestitution || !p.m_combinedFriction) {
                invalid.mark(m->getBody0());
                invalid.mark(m->getBody1());
                continue;
            }
            if(profile==2 && m->getNumContacts()!=4) {
                invalid.mark(a);invalid.mark(b);continue;
            }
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
            if(end-first<2 && !needsPatch(column[first].box,column[first].base,*column[first].pair))continue;
            int i=first;
            for(;i<end;i++){
                auto& l=column[i];
                if(invalid.has(l.box) || (l.base->getInvMass() && !supported.has(l.base)))break;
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
            for(i=first;i<end;i++){
                auto* box=column[i].box;
                if(done.mark(box))continue;
                auto& s=m_tmpSolverBodyPool[box->getCompanionId()];
                s.m_linearVelocity+=s.m_externalForceImpulse;
                s.m_angularVelocity+=s.m_externalTorqueImpulse;
                s.m_externalForceImpulse.setZero();
                s.m_externalTorqueImpulse.setZero();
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
                if(!invalid.mark(l.box))integrateColumn(m_tmpSolverBodyPool[l.box->getCompanionId()],info.m_timeStep);
                l.face->publish(*l.pair,l.pair->getBody0()==l.box,l.box->getWorldTransform(),l.base->getWorldTransform());
            }
        }
    }
    void convertContacts(btPersistentManifold** list,int count,const btContactSolverInfo& info) override {
        if(!profile) return btSequentialImpulseConstraintSolver::convertContacts(list,count,info);
        Slots done;
        if(count>1 || (count && profile==2)) {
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
        MeasuredWorld::integrateTransforms(dt);
        auto* contacts=static_cast<ContactSolver*>(getConstraintSolver());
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
