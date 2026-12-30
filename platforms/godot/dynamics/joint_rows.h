#pragma once

// GodotPhysics applies a fraction of the velocity error on each iteration.
// Express that recurrence as the velocity target of a Bullet solver row.
// Leave interactions with other constraints and contacts to Bullet.
static float rowTarget(float initial,float bias,float softness,float damping,int iterations) {
    float gain=0;
    const float keep=1-softness*damping;
    for(int i=0;i<iterations;i++) gain=softness+keep*gain;
    float result=initial+gain*(bias-damping*initial);
    return __builtin_isfinite(result)?result:initial;
}

// Jolt separates velocity constraints from positional stabilization.
// A Bullet action runs after integration, before publishing poses. Register
// only Jolt joints, with no per-step scan of the remaining world.
struct JointProjection : btActionInterface {
    btDynamicsWorld& world;
    float beta;
    JointProjection(btDynamicsWorld& w,float factor):world(w),beta(factor) {
        if(beta>0) world.addAction(this);
    }
    ~JointProjection() override { if(beta>0) world.removeAction(this); }
    void debugDraw(btIDebugDraw*) override {}
    void translate(btRigidBody& a,btRigidBody& b,btVector3 delta) {
        float sum=a.getInvMass()+b.getInvMass();
        if(sum<=0 || delta.length2()<1e-15f) return;
        delta*=beta/sum;
        if(a.getInvMass()) a.translate(delta*a.getInvMass());
        if(b.getInvMass()) b.translate(-delta*b.getInvMass());
    }
    void correctAngle(btRigidBody& one,btRigidBody& two,const btVector3& axis,float error) {
        float da=one.computeAngularImpulseDenominator(axis);
        float db=two.computeAngularImpulseDenominator(axis);
        if(da+db<=0) return;
        float factor=beta*error/(da+db);
        auto rotate=[&](btRigidBody& body,float angle) {
            auto t=body.getWorldTransform();
            t.setRotation((btQuaternion(axis,angle)*t.getRotation()).normalized());
            body.setCenterOfMassTransform(t);
        };
        if(da>0) rotate(one,da*factor);
        if(db>0) rotate(two,-db*factor);
    }
    static float excess(float position,float low,float high) {
        return low>high?0:position-btClamped(position,low,high);
    }
};

// Jolt point constraints solve all three components together. Keep the
// accumulated impulse on the joint so it follows the joint's lifetime.
struct ChainPin final : btPoint2PointConstraint {
    static constexpr int tag=0x43504e;
    btVector3 armA,armB,impulse{0,0,0};
    btMatrix3x3 mass;
    btDynamicsWorld& world;
    ChainPin* next=nullptr;
    struct Group final : btActionInterface {
        ChainPin* first=nullptr;
        int steps=0;
        float bias=0;
        void debugDraw(btIDebugDraw*) override {}
        void updateAction(btCollisionWorld*,btScalar) override {
            // Repeat over the whole chain. Combining the passes into one
            // factor is only valid for a single joint with an immobile pivot.
            for(int k=0;k<steps;k++)
                for(auto* pin=first;pin;pin=pin->next)
                    if(pin->isEnabled() && (pin->m_rbA.isActive() || pin->m_rbB.isActive()))
                        pin->project(bias);
        }
    };
    static Group group;
    ChainPin(btRigidBody& a,btRigidBody& b,btVector3 pa,btVector3 pb,btDynamicsWorld& w,int steps,float bias):
        btPoint2PointConstraint(a,b,pa,pb),world(w) {
        setUserConstraintType(tag);
        if(!group.first) {
            group.steps=steps;
            group.bias=bias;
            world.addAction(&group);
        }
        auto** tail=&group.first;
        while(*tail) tail=&(*tail)->next;
        *tail=this;
    }
    ~ChainPin() override {
        auto** tail=&group.first;
        while(*tail && *tail!=this) tail=&(*tail)->next;
        if(*tail) *tail=next;
        if(!group.first) world.removeAction(&group);
    }
    void getInfo1(btConstraintInfo1* info) override {
        info->m_numConstraintRows=info->nub=0;
    }
    static btMatrix3x3 angularMass(const btRigidBody& b,btVector3 r) {
        btMatrix3x3 cross(0,-r.z(),r.y(),r.z(),0,-r.x(),-r.y(),r.x(),0);
        return cross*b.getInvInertiaTensorWorld()*cross.transpose();
    }
    bool prepare() {
        float inv=m_rbA.getInvMass()+m_rbB.getInvMass();
        if(inv<=0) return false;
        armA=m_rbA.getWorldTransform().getBasis()*getPivotInA();
        armB=m_rbB.getWorldTransform().getBasis()*getPivotInB();
        auto k=angularMass(m_rbA,armA)+angularMass(m_rbB,armB);
        for(int i=0;i<3;i++) k[i][i]+=inv;
        mass=k.inverse();
        return true;
    }
    static void move(btRigidBody& b,const btVector3& r,const btVector3& push) {
        if(!b.getInvMass()) return;
        auto pose=b.getWorldTransform();
        pose.getOrigin()+=b.getInvMass()*push*b.getLinearFactor();
        auto spin=(b.getInvInertiaTensorWorld()*r.cross(push))*b.getAngularFactor();
        auto rot=pose.getRotation();
        pose.setRotation((rot+(spin*rot)*0.5f).normalized());
        b.setCenterOfMassTransform(pose);
    }
    void project(float bias) {
        if(!prepare()) return;
        auto delta=m_rbB.getCenterOfMassPosition()-m_rbA.getCenterOfMassPosition()+armB-armA;
        auto push=mass*(bias*delta);
        move(m_rbA,armA,push);
        move(m_rbB,armB,-push);
    }
    static btVector3 speed(btSolverBody& body,btVector3 arm) {
        btVector3 v;
        body.getVelocityInLocalPointNoDelta(arm,v);
        return v+body.m_deltaLinearVelocity+body.m_deltaAngularVelocity.cross(arm);
    }
    void apply(btSolverBody& a,btSolverBody& b,const btVector3& push) {
        a.internalApplyImpulse(push*m_rbA.getInvMass(),m_rbA.getInvInertiaTensorWorld()*armA.cross(push),1);
        b.internalApplyImpulse(push*m_rbB.getInvMass(),m_rbB.getInvInertiaTensorWorld()*armB.cross(push),-1);
    }
    void solveConstraintObsolete(btSolverBody& a,btSolverBody& b,btScalar) override {
        if(!m_rbA.getInvMass() && !m_rbB.getInvMass()) return;
        auto change=mass*(speed(b,armB)-speed(a,armA));
        impulse+=change;
        apply(a,b,change);
    }
};
ChainPin::Group ChainPin::group;

struct SliderRows final : btSliderConstraint,JointProjection {
    SliderRows(btRigidBody& a,btRigidBody& b,const btTransform& fa,const btTransform& fb,
               btDynamicsWorld& w,float factor):btSliderConstraint(a,b,fa,fb,true),JointProjection(w,factor) {}
    void updateAction(btCollisionWorld*,btScalar) override {
        auto a=m_rbA.getWorldTransform()*getFrameOffsetA();
        auto b=m_rbB.getWorldTransform()*getFrameOffsetB();
        auto axis=a.getBasis().getColumn(0);
        float distance=axis.dot(b.getOrigin()-a.getOrigin());
        translate(m_rbA,m_rbB,axis*excess(distance,getLowerLinLimit(),getUpperLinLimit()));
    }
    bool driveTwist() { return beta>=0 || getDampingDirAng()!=0; }
    void getInfo1(btConstraintInfo1* info) override {
        btSliderConstraint::getInfo1(info);
        if(!getSolveAngLimit() && driveTwist()) {
            info->m_numConstraintRows++;
            info->nub--;
        }
    }
    void getInfo2(btConstraintInfo2* info) override {
        btSliderConstraint::getInfo2(info);
        const auto axis=getCalculatedTransformA().getBasis().getColumn(0);
        if(getSolveAngLimit() || driveTwist()) {
            // GodotPhysics damps axial motion inside the angular bounds.
            // Jolt's slider locks all rotation.
            int row=(4+int(getSolveLinLimit()))*info->rowskip;
            for(int j=0;j<3;j++) {
                info->m_J1angularAxis[row+j]=axis[j];
                info->m_J2angularAxis[row+j]=-axis[j];
            }
            float speed=axis.dot(m_rbA.getAngularVelocity()-m_rbB.getAngularVelocity());
            bool stop=getSolveAngLimit();
            info->m_constraintError[row]=beta>=0?0:rowTarget(speed,
                info->fps*getAngDepth()*getRestitutionLimAng(),
                stop?getSoftnessLimAng():getSoftnessDirAng(),
                stop?getDampingLimAng():getDampingDirAng(),info->m_numIterations);
            info->m_lowerLimit[row]=-SIMD_INFINITY;
            info->m_upperLimit[row]=SIMD_INFINITY;
        }
        if(!getSolveLinLimit()) return;
        // The first four rows maintain alignment. The axial row in
        // GodotPhysics stays bilateral while the slider is outside its range.
        const int i=4*info->rowskip;
        if(beta>=0) {
            info->m_constraintError[i]=0;
            return;
        }
        float speed=axis.dot(m_rbA.getLinearVelocity()-m_rbB.getLinearVelocity());
        info->m_constraintError[i]=rowTarget(speed,info->fps*getLinDepth()*getRestitutionLimLin(),
            getSoftnessLimLin(),getDampingLimLin(),info->m_numIterations);
        info->m_lowerLimit[i]=-SIMD_INFINITY;
        info->m_upperLimit[i]=SIMD_INFINITY;
    }
};

struct SixRows final : btGeneric6DofSpring2Constraint,JointProjection {
    static constexpr int tag=0x435358;
    SixRows(btRigidBody& a,btRigidBody& b,const btTransform& fa,const btTransform& fb,
            btDynamicsWorld& w,float factor):btGeneric6DofSpring2Constraint(a,b,fa,fb),JointProjection(w,factor) {
        if(factor<0) setUserConstraintType(tag);
    }
    void updateAction(btCollisionWorld*,btScalar) override {
        auto a=m_rbA.getWorldTransform()*m_frameInA;
        auto b=m_rbB.getWorldTransform()*m_frameInB;
        auto delta=a.invXform(b.getOrigin());
        for(int i=0;i<3;i++)
            delta[i]=excess(delta[i],m_linearLimits.m_lowerLimit[i],m_linearLimits.m_upperLimit[i]);
        translate(m_rbA,m_rbB,a.getBasis()*delta);
        calculateTransforms();
        if(pyramid()) { measure(true); return; }
        for(int i=0;i<3;i++) {
            auto& limit=m_angularLimits[i];
            float error=excess(getAngle(i),limit.m_loLimit,limit.m_hiLimit);
            if(btFabs(error)>1e-7f) correctAngle(m_rbA,m_rbB,getAxis(i),-error);
        }
    }
    // Jolt decomposes the relative orientation into twist around local X
    // and swing of that X direction. Two simultaneous swing stops constrain
    // one direction, leaving the velocity tangent to the boundary free.
    btVector3 axes[2];
    int active,firstAngular;
    bool pyramid() const {
        if(beta<0) return false;
        for(int i=1;i<3;i++)
            if(m_angularLimits[i].m_loLimit==m_angularLimits[i].m_hiLimit) return false;
        return true;
    }
    void measure(bool project) {
        active=0;
        auto a=m_calculatedTransformA.getRotation();
        auto b=m_calculatedTransformB.getRotation();
        auto q=a.inverse()*b;
        if(q.w()<0) q=-q;
        btQuaternion twist(q.x(),0,0,q.w());
        if(twist.length2()<1e-12f) return;
        twist.normalize();
        auto swing=q*twist.inverse();
        auto clamp=[&](int i,float angle) {
            const auto& m=m_angularLimits[i];
            return m.m_loLimit>m.m_hiLimit?angle:btClamped(angle,-m.m_hiLimit,-m.m_loLimit);
        };
        float x=2*btAtan2(twist.x(),twist.w());
        float y=2*btAtan2(swing.y(),swing.w());
        float z=2*btAtan2(swing.z(),swing.w());
        float tx=clamp(0,x),ty=clamp(1,y),tz=clamp(2,z);
        bool locked=m_angularLimits[0].m_loLimit==m_angularLimits[0].m_hiLimit;
        if(!locked && x==tx && y==ty && z==tz) return;
        auto current=m_calculatedTransformB.getBasis().getColumn(0);
        if(y!=ty || z!=tz) {
            const float cy=btCos(ty*.5f),cz=btCos(tz*.5f);
            swing=btQuaternion(0,btSin(ty*.5f)*cz,cy*btSin(tz*.5f),cy*cz).normalized();
            auto normal=quatRotate(a*swing,{1,0,0}).cross(current);
            if(normal.length2()>1e-12f) axes[active++]=normal.normalized();
        }
        if(locked || x!=tx) {
            axes[active++]=x<tx?-current:current;
            twist=btQuaternion({1,0,0},tx);
        }
        if(project) {
            auto diff=b*(a*swing*twist).inverse();
            btVector3 v(diff.x(),diff.y(),diff.z());
            float len=v.length();
            if(len>1e-7f) correctAngle(m_rbA,m_rbB,v/len,2*len);
        }
    }
    // Coupled axes must feed each intermediate impulse to their neighbours.
    // A single precomputed target based on an isolated axis is insufficient.
    void relaxAngular(btSolverConstraint* rows) {
        for(int i=0;i<3;i++) {
            auto& motor=m_angularLimits[i];
            if(motor.m_currentLimit) {
                float amount=angularSoftness[i]*(1+motor.m_bounce);
                rows->m_rhs*=amount;
                // Bullet divides by this factor when computing the residual.
                rows->m_jacDiagABInv*=btMax(1e-12f,amount*angularDamping[i]);
                ++rows;
            }
            if(motor.m_enableMotor) ++rows;
        }
    }
    btVector3 softness,damping,angularSoftness,angularDamping;
    int angularRows;
    void getInfo1(btConstraintInfo1* info) override {
        btGeneric6DofSpring2Constraint::getInfo1(info);
        active=0;
        if(pyramid()) {
            measure(false);
            for(auto& motor:m_angularLimits) if(motor.m_currentLimit) {
                info->m_numConstraintRows-=motor.m_currentLimit==4?2:1;
                motor.m_currentLimit=0;
            }
        } else if(beta<0) {
            // GodotPhysics treats even a zero-width limit as inactive until
            // the two frames have actually separated.
            for(auto& motor:m_angularLimits)
                if(motor.m_currentLimit==3 && motor.m_currentLimitError==0) {
                    motor.m_currentLimit=0;
                    info->m_numConstraintRows--;
                }
        }
        for(auto& motor:m_angularLimits) if(motor.m_currentLimit==4) {
            info->m_numConstraintRows--;
            if(motor.m_currentLimitErrorHi>0) motor.m_currentLimitError=motor.m_currentLimitErrorHi;
            else if(motor.m_currentLimitError>=0) {
                motor.m_currentLimit=0;
                info->m_numConstraintRows--;
                continue;
            }
            motor.m_currentLimit=3;
        }
        angularRows=info->m_numConstraintRows;
        for(int i=0;i<3;i++) {
            if(m_linearLimits.m_enableSpring[i]) angularRows--;
            if(m_linearLimits.m_enableMotor[i]) angularRows--;
            int& limit=m_linearLimits.m_currentLimit[i];
            if(limit==0) continue;
            if(limit==4) {
                // Spring2 normally builds two predictive rows. GodotPhysics
                // activates one stop only after crossing a limit.
                angularRows-=2;
                float& low=m_linearLimits.m_currentLimitError[i];
                float high=m_linearLimits.m_currentLimitErrorHi[i];
                if(high>0) low=high;
                else if(low>=0) {
                    limit=0;
                    info->m_numConstraintRows-=2;
                    continue;
                }
                limit=3;
                info->m_numConstraintRows--;
            } else angularRows--;
        }
        firstAngular=info->m_numConstraintRows;
        info->m_numConstraintRows+=active;
    }
    void getInfo2(btConstraintInfo2* info) override {
        if(beta>=0) {
            // Implicit linear spring. Fold its velocity-dependent impulse
            // into Bullet's explicit stiffness and drag for this step only.
            const float h=1/info->fps,invMass=m_rbA.getInvMass()+m_rbB.getInvMass();
            auto k=m_linearLimits.m_springStiffness,d=m_linearLimits.m_springDamping;
            for(int i=0;i<3;i++) if(m_linearLimits.m_enableSpring[i]) {
                float drag=d[i]+h*k[i],denom=1+h*invMass*drag;
                m_linearLimits.m_springStiffness[i]=k[i]/denom;
                m_linearLimits.m_springDamping[i]=drag/denom;
            }
            btGeneric6DofSpring2Constraint::getInfo2(info);
            m_linearLimits.m_springStiffness=k;
            m_linearLimits.m_springDamping=d;
            for(int i=0;i<active;i++) {
                int k=(firstAngular+i)*info->rowskip;
                for(int j=0;j<3;j++) {
                    info->m_J1angularAxis[k+j]=axes[i][j];
                    info->m_J2angularAxis[k+j]=-axes[i][j];
                }
                info->m_constraintError[k]=0;
                bool locked=i==active-1 && m_angularLimits[0].m_loLimit==m_angularLimits[0].m_hiLimit;
                info->m_lowerLimit[k]=locked?-SIMD_INFINITY:0;
            }
            return;
        }
        btGeneric6DofSpring2Constraint::getInfo2(info);
        int row=0;
        for(int i=0;i<3;i++) {
            auto& motor=m_angularLimits[i];
            if(motor.m_currentLimit) {
                int k=row++*info->rowskip;
                float speed=getAxis(i).dot(m_rbA.getAngularVelocity()-m_rbB.getAngularVelocity());
                auto& target=info->m_constraintError[k];
                // GodotPhysics keeps the Euler Jacobian axes unnormalised.
                // Bullet normalises them, so rescale the target velocity.
                float span=btFabs(btCos(getAngle(1)));
                if(span>1e-4f) target/=span;
                target+=speed*(1-angularDamping[i]);
            }
            if(motor.m_enableMotor) row++;
        }
        row=angularRows;
        for(int i=0;i<3;i++) {
            if(!m_linearLimits.m_currentLimit[i]) continue;
            int k=row++*info->rowskip;
            auto axis=m_calculatedTransformA.getBasis().getColumn(i);
            float speed=axis.dot(m_rbA.getLinearVelocity()-m_rbB.getLinearVelocity());
            float& target=info->m_constraintError[k];
            target=rowTarget(speed,target,softness[i],damping[i],info->m_numIterations);
            if(m_linearLimits.m_lowerLimit[i]<m_linearLimits.m_upperLimit[i]) {
                if(m_linearLimits.m_currentLimitError[i]>0) info->m_lowerLimit[k]=0;
                else info->m_upperLimit[k]=0;
            }
        }
    }
};

// Keep Bullet's pivot rows and add one unilateral angular row per active
// cone boundary. GodotPhysics measures swing on two projected planes.
struct ConeRows final : btPoint2PointConstraint,JointProjection {
    btMatrix3x3 frameA,frameB;
    btVector3 axes[2];
    float errors[2],swing,twist,bias,softness,relax;
    int active;
    ConeRows(btRigidBody& a,btRigidBody& b,const btTransform& fa,const btTransform& fb,const float* p,btDynamicsWorld& w,float factor):
        btPoint2PointConstraint(a,b,fa.getOrigin(),fb.getOrigin()),
        JointProjection(w,factor),frameA(fa.getBasis()),frameB(fb.getBasis()),swing(p[0]),twist(p[1]),bias(p[2]),softness(p[3]),relax(p[4]) {}
    static float projected(float cross,float dot) {
        float length2=cross*cross+dot*dot;
        return length2>1e-12f?btAtan2Fast(cross,dot)*length2/(length2+0.01f):0;
    }
    void updateAction(btCollisionWorld*,btScalar) override {
        measure();
        for(int i=0;i<active;i++) {
            correctAngle(m_rbA,m_rbB,axes[i],errors[i]);
        }
    }
    void measure() {
        const auto a=m_rbA.getWorldTransform().getBasis()*frameA;
        const auto b=m_rbB.getWorldTransform().getBasis()*frameB;
        const auto u=a.getColumn(0),v=b.getColumn(0);
        const float dot=u.dot(v);
        active=0;
        if(swing>0) {
            float y=projected(a.getColumn(1).dot(v),dot);
            float z=projected(a.getColumn(2).dot(v),dot);
            float error=(y*y+z*z)/(swing*swing)-1;
            auto axis=u.cross(v);
            if(beta>=0) error=btAtan2(axis.length(),dot)-swing;
            if(error>0 && axis.length2()>1e-12f) {
                axes[active]=axis.normalized();
                errors[active++]=error;
            }
        }
        auto mid=u+v;
        if(twist>=0 && mid.length2()>1e-12f) {
            auto aligned=quatRotate(shortestArcQuat(v,u),b.getColumn(1));
            float angle=btAtan2Fast(aligned.dot(a.getColumn(2)),aligned.dot(a.getColumn(1)));
            if(beta>=0) angle=btAtan2(aligned.dot(a.getColumn(2)),aligned.dot(a.getColumn(1)));
            if(btFabs(angle)>twist*(beta>=0?1.f:twist>0.05f?softness:0.f)) {
                auto twistAxis=beta>=0?v:mid.normalized();
                axes[active]=angle<0?-twistAxis:twistAxis;
                errors[active++]=btFabs(angle)-twist;
            }
        }
    }
    void getInfo1(btConstraintInfo1* info) override {
        btPoint2PointConstraint::getInfo1(info);
        measure();
        info->m_numConstraintRows+=active;
    }
    void getInfo2(btConstraintInfo2* info) override {
        btPoint2PointConstraint::getInfo2(info);
        for(int i=0;i<active;i++) {
            int k=(3+i)*info->rowskip;
            for(int j=0;j<3;j++) {
                info->m_J1angularAxis[k+j]=axes[i][j];
                info->m_J2angularAxis[k+j]=-axes[i][j];
            }
            float speed=axes[i].dot(m_rbA.getAngularVelocity()-m_rbB.getAngularVelocity());
            info->m_constraintError[k]=beta>=0?0:rowTarget(speed,errors[i]*bias*info->fps,1,relax*relax,info->m_numIterations);
            info->m_lowerLimit[k]=0;
        }
    }
};
