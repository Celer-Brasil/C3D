#pragma once
// Fence3D.swing at 30 Hz. Phase is continuous across reversals, including
// when a second tap arrives between two fixed ticks.
struct GDGate {
    float from, angle;
    int tick, first;
    bool open;

    void toggle() {
        open=!open;
        from=angle;
        tick=0;
    }

    template<class Object>
    void advance(Object& leaf) {
        using namespace c3d;
        if (tick<17) {
            const float t=min(1.f,++tick*(2.f/33));
            const float blend=.5f-.5f*cosine(int(t*32768+.5f));
            angle=gdLerp(from,open?102.f:0.f,blend);
        }
        leaf.yaw=-int(angle*(65536.f/360)+.5f);
    }

    // Subdivide the long box before rotating it. Using a single world
    // AABB for the open leaf would block the passage beside the hinge.
    template<class State, class Object>
    void collide(State& s,const Object& leaf,c3d::Vec center,c3d::Vec along,c3d::Vec across) const {
        using namespace c3d;
        float c=cosine(leaf.yaw), d=sine(leaf.yaw);
        auto turn=[&](Vec p) { return Vec{p.x*c-p.y*d,p.x*d+p.y*c,0}; };
        center=leaf.pos+turn(center);
        along=turn(along)*.125f;
        across=turn(across);
        float w=size(along.x)+size(across.x), h=size(along.y)+size(across.y);
        for (int i=0;i<8;++i) {
            auto p=center+along*float(2*i-7);
            auto* q=s.solid[first+i];
            q[0]=p.x-w; q[1]=p.y-h; q[2]=p.x+w; q[3]=p.y+h;
        }
    }
};
