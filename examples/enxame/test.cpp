// Host check for old APP1, rejected, late and successful jobs.
#include "main.cpp"
#include <cassert>
#include <cstdio>
#include <cstring>

static CelerAgent result[CELER_SWARM_BATCH];
static int mode;
static unsigned calls;
static uint32_t submit(void*, const CelerAgent* src, unsigned n, unsigned batch) {
    if (mode == 1) return 0;
    CelerSwarmGrid g;
    celerSwarmIndex(&g,src,n);
    celerSwarmRange(&g,src,0,batch,result);
    return ++calls;
}
static int take(void*, uint32_t ticket, CelerAgent* dst, unsigned batch) {
    assert(ticket == calls);
    if (mode == 2) return 0;
    memcpy(dst,result,batch*sizeof(*result));
    return 1;
}
static uint16_t fb[2][600*1024];
int main() {
    SwarmBudget limits;
    limits.reset(384);
    for (unsigned i=0; i<8; ++i) limits.feedback(128,128);
    assert(limits.limit==136);
    limits.feedback(136,0);
    assert(limits.limit==113);
    limits.feedback(0,0);
    assert(limits.limit==113);
    CelerAppFrameSwarm api{};
    auto& v=api.video;
    auto& jobs=v.audio.touch.assets.jobs;
    auto& f=jobs.base;
    api.swarmAbi=CELER_APP_SWARM_V1;
    api.submit=submit;
    api.take=take;
    api.stop=[](void*){};
    f.width=1024; f.height=600;
    CelerAgent ref[512],curr[512],next[512];
    for (mode=0; mode<4; ++mode) {
        f.bytes=mode ? sizeof(api) : sizeof(v);
        jobs.forkFrame=[](void*,void(*fn)(void*),void* arg) { fn(arg); return 1; };
        jobs.joinFrame=[](void*){};
        reset(512);
        memcpy(curr,group[0],sizeof(curr));
        for (unsigned step=0; step<48; ++step) {
            CelerSwarmGrid g;
            celerSwarmIndex(&g,curr,512);
            celerSwarmRange(&g,curr,0,512,ref);
            SwarmStep sim{};
            unsigned batch=1+step*43%256;
            assert(sim.begin(&f,curr,next,512,batch));
            if (step%8==0) {
                assert(draw(&f,&v,curr,512,fb[mode==3],1024,0)&1);
                auto& s=state(mem);
                assert(!s.dropped && s.batch[0].submitted+s.batch[1].submitted==4096);
            }
            assert(sim.finish(&f)==(mode==3 ? batch : 0u));
            assert(!memcmp(ref,next,sizeof(ref)));
            memcpy(curr,next,sizeof(curr));
        }
        CelerSwarmGrid g;
        celerSwarmIndex(&g,curr,128);
        celerSwarmRange(&g,curr,0,128,ref);
        SwarmStep all{};
        assert(all.begin(&f,curr,next,128,128));
        assert(all.dual == (mode<2));
        assert(all.finish(&f)==(mode==3 ? 128u : 0u));
        assert(!memcmp(ref,next,128*sizeof(*ref)));
        if (mode==3) assert(!memcmp(fb[0],fb[1],sizeof(fb[0])));
    }
    assert(calls==98);
    SwarmStep sim{};
    assert(!sim.begin(&f,curr,curr,512,16));
    assert(!sim.begin(&f,curr,next,513,16));
    assert(!sim.begin(&f,curr,next,0,16));
    puts("Enxame OK");
}
