#pragma once

// Joint-space partial hit. The shared PuppetKernel fits the sixteen bodies
// during export. No bodies are allocated or mounted by the frame loop.
namespace puppet {
constexpr int parts=16;
struct Joint {
    int slot;
    float kick, spring, drag, low, high;
};

struct Body {
    float angle[parts], rate[parts];
    float hp, queued;
    float x, y;
    int delay, life, hit, age;

    void impulse(float amount,int latency) {
        if (!queued) delay=latency;
        queued=c3d::min(2.f,queued+amount);
    }

    void step(const Joint* joints,int count) {
        if (hit) --hit;
        float force=0;
        if (queued>0 && --delay<=0) {
            force=queued; queued=0;
            life=60; hit=9;
        }
        if (!life) return;
        --life;
        for (int i=0; i<count; ++i) {
            const auto& joint=joints[i];
            float& x=angle[joint.slot];
            float& v=rate[joint.slot];
            // Implicit spring at 30 Hz. Coefficients include dt, the mass
            // distribution and the damping ratio from the exported profile.
            v=(v+force*joint.kick-joint.spring*x)*joint.drag;
            x+=v;
            if (x<joint.low || x>joint.high) {
                x=c3d::clamp(x,joint.low,joint.high);
                v=0;
            }
            if (!life) x=v=0;
        }
    }

    template<class Object> void play(Object& obj,int clip,float speed) {
        // The simulation owns the clock even when a frame covers 2-3 ticks.
        if (obj.clip!=clip) {
            obj.oldClip=obj.clip; obj.oldTime=obj.time; obj.oldMode=obj.mode;
            obj.clip=clip; obj.mode=0; obj.time=0; age=0;
            obj.blendLength=.1f;
        }
        obj.speed=0;
        obj.time+=speed*(1.f/30.f);
        if (age<4) ++age;
        obj.blend=obj.oldClip>=0 && age<=3?(4-age)*(1.f/30.f):0;
    }

    template<class Pose> void apply(Pose& pose) const {
        if (!life) return;
        for (int i=0;i<parts;++i)
        {
            const float a=angle[i]*10430.378f;
            pose.turn[i][0]=int16_t(pose.turn[i][0]+int(a*x));
            pose.turn[i][1]=int16_t(pose.turn[i][1]+int(a*y));
        }
    }
};
}
