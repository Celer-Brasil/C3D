// One-shot bursts and continuous trails. Integrate in world space from the
// transform at emission. The original texture is a small coverage mask.
extern "C" bool projectOverlay(float, float, float, float *);
#if BURST_COUNT
struct BurstState {
    int gen;
    float age;
    float x, y, z;
};
static BurstState burstState[sizeof(emitters) / sizeof(*emitters)];

bool advanceBursts(float dt) {
    bool repaint = false;
    for (unsigned e=0; e<sizeof(emitters)/sizeof(*emitters); ++e) {
        const auto &spec = bursts[emitters[e][1]];
        int defIndex=emitters[e][0], id=byDef[defIndex];
        auto &b=burstState[e];
        repaint |= b.gen != 0;
        if (!id || nodes[id].def!=defIndex || !nodes[id].inside ||
            !truth(nodes[id].v[P_emitting])) {
            b.gen=0;
            continue;
        }
        auto &node=nodes[id];
        if (node.gen!=b.gen) {
            b.gen=node.gen;
            b.age=0;
            V parent=transformAt(node.parent,true);
            V offset=rotate(vec3(spec.origin[0],spec.origin[1],spec.origin[2]),
                            vec3(parent.rx,parent.ry,parent.rz));
            b.x=parent.x+offset.x;
            b.y=parent.y+offset.y;
            b.z=parent.z+offset.z;
        } else b.age+=dt;
        repaint=true;
        if (b.age>=spec.duration) {
            node.v[P_emitting]=boolean(false);
            b.gen=0;
        }
    }
    return repaint;
}

#endif

static void drawParticle(const Burst &s, float fraction, float px, float py, float pz,
                         uint16_t *target = nullptr, int scale = 1, float cs = 1, float sn = 0) {
    float frame=fraction*16;
    int k=lo(15,int(frame));
    float width=s.size[k]+(s.size[k+1]-s.size[k])*(frame-k);
    int weight=roundToInt((frame-k)*32);
    int c=s.color[k], next=s.color[k+1];
    int opacity=((c>>16)*(32-weight)+(next>>16)*weight+16)>>5;
    if (!opacity || width<=0) return;
    int color=pixel(mixPixel(pixel(c),32-weight,lanes(next)*weight));
    float pos[3];
    if (!projectOverlay(px,py,pz,pos)) return;
    int stride = target ? SX / scale : screen->stride;
    if (!target) target = screen->pixels;
    pos[0] /= scale;
    pos[1] /= scale;
    float size=width*pos[2]/scale;
    if (size<1 || pos[0]+size<0 || pos[1]+size<0 ||
        pos[0]-size>SX/scale || pos[1]-size>SY/scale) return;
    int side=lo(192/scale,roundToInt(size)), x=roundToInt(pos[0])-side/2, y0=roundToInt(pos[1])-side/2;
    for (int row=hi(0,-y0);row<lo(side,SY/scale-y0);++row) {
        const auto *mask=s.mask+16*(row*16/side);
        auto *dst=target+(row+y0)*stride;
        for (int col=hi(0,-x);col<lo(side,SX/scale-x);++col) {
            int sample;
#ifdef WITH_TRAIL_MOTION
            if (cs != 1 || sn != 0) {
                float u = (col + .5f) * (16.f/side) - 8;
                float v = (row + .5f) * (16.f/side) - 8;
                float x = 8 + u*cs + v*sn, y = 8 - u*sn + v*cs;
                if (x < 0 || y < 0 || x >= 16 || y >= 16) continue;
                sample = s.mask[int(y)*16 + int(x)];
            } else
#endif
                sample = mask[col*16/side];
            int alpha=(sample*opacity+16)>>5;
            if (!alpha) continue;
            auto &out=dst[x+col];
            if (!s.additive) {
                blend(out,color,alpha);
            } else {
                int old=pixel(out);
                int rr=lo(31,(old>>11)+((color>>11)*alpha>>5));
                int gg=lo(63,((old>>5)&63)+(((color>>5)&63)*alpha>>5));
                int bb=lo(31,(old&31)+((color&31)*alpha>>5));
                out=pixel((rr<<11)|(gg<<5)|bb);
            }
        }
    }
}

#if TRAIL_COUNT
#include "trails.h"
#endif

bool advanceParticles(float dt) {
    bool repaint = false;
#if BURST_COUNT
    repaint = advanceBursts(dt);
#endif
#if TRAIL_COUNT && TRAIL_SCALE == 1
    repaint |= trailDirty;
    for (const auto &state : trailState) repaint |= state.live != 0;
    trailDirty = false;
#endif
    return repaint;
}

void drawParticles() {
#if TRAIL_COUNT && TRAIL_SCALE == 1
    drawTrails();
#endif
#if BURST_COUNT
    for (unsigned e=0; e<sizeof(emitters)/sizeof(*emitters); ++e) {
        auto &b=burstState[e];
        if (!b.gen) continue;
        const auto &s=bursts[emitters[e][1]];
        float t=b.age, spread=sinf(s.spread);
        // Repeat the same directions on successive frames. Do not advance
        // the gameplay RNG while drawing or share it with another emitter.
        unsigned seed=unsigned(b.gen)*7919u;
        auto unit=[&seed]() {
            seed=1664525u*seed+1013904223u;
            return (seed>>8)*(1.f/16777216.f);
        };
        for (int j=0;j<s.count;++j) {
            float y=unit()*2-1, a=unit()*6.2831853f;
            float r=sqrtf(1-y*y);
            float dir[3]={r*cosf(a),y,r*sinf(a)};
            float speed=s.minimum+unit()*(s.speed-s.minimum);
            float radius=s.radius;
            if (s.volume) {
                // max(U1,U2,U3) has CDF r^3, uniform by sphere volume.
                for (int k=0;k<3;++k) {
                    float u=unit();
                    if (!k || u>radius) radius=u;
                }
                radius*=s.radius;
            }
            float lifetime=s.duration*(1-s.randomness*unit());
            if (t>=lifetime) continue;
            float w[3], norm=0;
            for (int i=0;i<3;++i) {
                w[i]=s.axis[i]+spread*dir[i];
                norm+=w[i]*w[i];
            }
            float speedTime=t*speed/sqrtf(norm+1.e-9f);
            for (int i=0;i<3;++i)
                w[i]=dir[i]*radius+w[i]*speedTime+s.gravity[i]*t*t*.5f;
            drawParticle(s, t/lifetime, b.x+w[0], b.y+w[1], b.z+w[2]);
        }
    }
#endif
}
