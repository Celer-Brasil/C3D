// A/B in one APP1 image. Identical positions, camera, mesh and simulation clock.
#ifdef __riscv
#pragma GCC optimize("O3")
#endif
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#define C3D_PIXEL_SCALE
#define C3D_STRIP_HEIGHT 4
#define C3D_PROFILE_GEOMETRY
#define C3D_FLAT_MATERIALS
#define C3D_MAX_VERTICES 32
#define C3D_MAX_TRIANGLES 4608
#define C3D_MESH_COPIES 512
#define C3D_MOVING_COPIES
#define C3D_COPY_MASK 3u
#define core_frame swarmFrame
#define core_set swarmSet
#include "../../engine.cpp"
#include "../../platforms/celeros/swarm.h"

namespace {
struct Model {
    Pack pack;
    Bone root;
    Vertex vertices[10];
    Face faces[8];
};
constexpr Model kite = {
    {kPackMagic,1,{{1,10,8,0,offsetof(Model,root),offsetof(Model,vertices),offsetof(Model,faces),0,5,4,.5f}}},
    {-1,0,0,0},
    {{0,510,0,0,0,127,0,{}}, {-590,-230,90,0,0,127,0,{}}, {0,-340,0,0,0,127,0,{}},
     {0,-90,195,0,0,127,0,{}}, {0,-60,-88,0,0,127,0,{}},
     {0,510,0,0,0,127,0,{}}, {590,-230,90,0,0,127,0,{}}, {0,-340,0,0,0,127,0,{}},
     {0,-90,195,0,0,127,0,{}}, {0,-60,-88,0,0,127,0,{}}},
    {{0,1,3,245,245,255,FaceDouble},{1,2,3,88,132,211,FaceDouble},
     {0,3,4,255,255,245,FaceDouble},{2,4,3,68,92,112,FaceDouble},
     {5,8,6,164,212,249,FaceDouble},{6,8,7,244,220,167,FaceDouble},
     {5,9,8,238,232,200,FaceDouble},{7,8,9,68,92,112,FaceDouble}}
};
alignas(64) uint8_t mem[kArena + sizeof(Model)];
CelerAgent group[2][CELER_SWARM_MAX];

void reset(unsigned n) {
    swarmSet(mem,SetReset,0);
    __builtin_memcpy(mem+kArena, &kite, sizeof(kite));
    swarmSet(mem,SetPack,kArena);
    swarmSet(mem,SetEyeY,-6500);
    swarmSet(mem,SetEyeZ,16500);
    swarmSet(mem,SetAtZ,500);
    swarmSet(mem,SetFocal,865);
    swarmSet(mem,SetSkyTop,0x08162f);
    swarmSet(mem,SetSkyBottom,0x25516b);
    swarmSet(mem,SetAmbient,0xffffff);
    for (int i=0; i<2; ++i) {
        swarmSet(mem,SetMesh | (i<<8),0);
        swarmSet(mem,SetTint | (i<<8),i ? 0xff8234 : 0x53ffff);
    }
    uint32_t seed=9462;
    auto rnd = [&]() { seed = seed*1664525u + 1013904223u; return seed>>8; };
    for (unsigned i=0; i<n; ++i)
        group[0][i] = {int16_t(int(rnd()%15400)-7700),int16_t(int(rnd()%8200)-4100),
            int16_t(rnd()%900),int16_t(int(rnd()%91)-45),int16_t(int(rnd()%91)-45),
            int16_t(rnd()%40),uint16_t(rnd()),0};
}

uint32_t draw(CelerAppFrame* f, CelerAppFrameVideo* v, const CelerAgent* a, unsigned n,
              uint16_t* pixels, int stride, uint32_t flags) {
    auto* io = reinterpret_cast<CelerIO*>(mem);
    auto& jobs = v->audio.touch.assets.jobs;
    io->magic=CELER_IO_V1; io->size=sizeof(*io);
    io->ctx=jobs.ctx; io->forkFrame=jobs.forkFrame; io->joinFrame=jobs.joinFrame;
    copyCount=n;
    for (unsigned i=0; i<n; ++i) {
        auto& p=a[i];
        copies[i]={{p.x*.001f,p.y*.001f,p.z*.001f},int(i&1),p.vz*28,p.bank*10,
                   (p.vy < 0 ? 32768 : 0) + (p.vy < 0 ? 1 : -1)*p.vx*120,1.f};
    }
    CelerVideoExt ext{};
    ext.base.size=sizeof(ext); ext.base.ctx=v->videoCtx; ext.work=v->videoWork;
    int mode=CELER_SCREEN_SWAP|CELER_SCREEN_VIDEO;
    if (flags & CELER_APP_VIDEO_RETAINED) mode |= CELER_SCREEN_RETAINED;
    CelerScreen s{pixels,stride,f->width,f->height,2,mode,nullptr,&ext};
    uint32_t result=swarmFrame(mem,20,&s);
    *io={};
    v->videoFlags=CELER_APP_VIDEO_SWAP;
    return result;
}

struct Run { unsigned n, batch; };
// A zero batch is the two-HP control. Auto uses only completed results.
constexpr unsigned Auto = 1;
#ifdef SWARM_MIDDLE
constexpr Run plan[]={{416,0},{416,Auto},{416,Auto},{416,0},
                      {448,Auto},{448,0},{448,0},{448,Auto}};
#else
constexpr Run plan[]={{384,0},{384,Auto},{384,Auto},{384,0},
                      {512,Auto},{512,0},{512,0},{512,Auto}};
#endif
constexpr unsigned warm=30, frames=180;
struct Totals {
    uint32_t sim, render, hits, sent, dual, drops, faces, hash, slow, agents;
    int64_t start, last;
    void report(CelerAppFrame* f, Run r, uint32_t wall) {
        char line[190]="SWARM";
        char* p=line+5;
        const uint32_t nums[]={r.n,r.batch,frames,wall,sim,render,hits,sent,dual,drops,faces,hash,slow,agents};
        for (uint32_t v: nums) {
            *p++=' ';
            char digits[10]; int i=0;
            do { digits[i++]=char('0'+v%10); v/=10; } while(v);
            while(i) *p++=digits[--i];
        }
        *p=0;
        f->log(line);
    }
};
Totals sum, samples[sizeof(plan)/sizeof(*plan)];
uint32_t walls[sizeof(plan)/sizeof(*plan)];
SwarmStep job;
SwarmBudget budget;
void complete(CelerAppFrame* f) {
    const int64_t start=f->micros();
    unsigned used=job.finish(f);
    budget.feedback(job.batch, used);
    sum.hits += used!=0;
    sum.agents += used;
    sum.sim += uint32_t(f->micros()-start);
    const auto* bytes=reinterpret_cast<const uint8_t*>(job.dst);
    for (unsigned i=0; i<job.n*sizeof(CelerAgent); ++i) sum.hash=(sum.hash^bytes[i])*16777619u;
}
unsigned run, frame;
}

extern "C" uint32_t core_app(CelerAppFrame* f) {
    if (f->bytes < sizeof(CelerAppFrameVideo)) return 10;
    auto* v=reinterpret_cast<CelerAppFrameVideo*>(f);
    if (v->videoAbi!=CELER_APP_VIDEO_V1 || !v->acquireFb) return 11;
    auto* lp=SwarmStep::extension(f);
    if (frame) complete(f);
    int64_t t=f->micros();
    if (frame>warm && t-sum.last>26000) ++sum.slow;
    if (frame==warm+frames) {
        samples[run]=sum;
        walls[run]=uint32_t(t-sum.start);
        if (lp) lp->stop(lp->swarmCtx);
        frame=0;
        if (++run==sizeof(plan)/sizeof(*plan)) {
            for (unsigned i=0; i<run; ++i) samples[i].report(f,plan[i],walls[i]);
            return 1;
        }
    }
    Run r=plan[run];
    if (!frame) { reset(r.n); budget.reset(r.n); }
    if (frame==warm) { sum={}; sum.start=t; }
    sum.last=t;
    int32_t stride=0; uint32_t flags=0;
    uint16_t* pixels=v->acquireFb(v->videoCtx,&stride,&flags);
    if (!pixels) return 12;
    CelerAgent *a=group[frame&1], *b=group[1-(frame&1)];
    int64_t begin=f->micros();
    if (!job.begin(f,a,b,r.n,r.batch==Auto ? budget.limit : r.batch)) return 13;
    int64_t mid=f->micros();
    uint32_t rc=draw(f,v,a,r.n,pixels,stride,flags);
    if (!(rc&1)) return 14;
    int64_t end=f->micros();
    sum.sim += uint32_t(mid-begin);
    sum.render += uint32_t(end-mid);
    sum.sent += job.ticket!=0;
    sum.dual += job.dual && (rc&2);
    auto& s=state(mem);
    sum.drops+=s.dropped;
    sum.faces+=s.batch[0].submitted+s.batch[1].submitted;
    ++frame;
    return 0;
}

#ifdef __riscv
// The freestanding APP1 linker has no libc.
extern "C" void* memset(void* dst, int v, size_t size) {
    auto *p=static_cast<uint8_t*>(dst);
    for (size_t i=0; i<size; ++i) p[i]=uint8_t(v);
    return dst;
}
#endif
