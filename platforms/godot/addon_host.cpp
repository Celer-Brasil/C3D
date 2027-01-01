// Deterministic ABI replay. Exercise direct presentation and the older canvas.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#define C3D_INPUT_TRACE(ms, axes) if ((ms) && std::getenv("C3D_TRACE_INPUT")) std::fprintf(stderr,"%u %d\n",unsigned(ms),int(axes))
#include "addon_app.cpp"

namespace {
static uint16_t fb[2][600*1024];
alignas(16) static uint8_t sram[32768];
static unsigned current;
static uint16_t* acquire(void*,int32_t* stride,uint32_t* flags) {
    *stride=1024;
    *flags=CELER_APP_VIDEO_DIRECT|CELER_APP_VIDEO_RETAINED;
    return fb[current];
}
static void* work(void*,uint32_t bytes) { return bytes<=sizeof(sram) ? sram : nullptr; }
struct HostApp {
    CelerAppFrameInput api{};
    CelerAppFrameVideo& video=api.transfers.swarm.video;
    CelerAppFrame& f=video.audio.touch.assets.jobs.base;
    explicit HostApp(bool legacy=false) {
        f.abi=CELER_APP_V1;
        f.bytes=legacy ? sizeof(f) : sizeof(api);
        f.width=f.stride=1024; f.height=600;
        f.pixels=fb[0]; f.touchX=f.touchY=-1;
        video.videoAbi=CELER_APP_VIDEO_V1;
        video.audio.touch.touchAbi=CELER_APP_TOUCH_V1;
        video.acquireFb=acquire;
        video.videoWork=work;
        api.inputAbi=CELER_APP_INPUT_V1;
        assert(addon::core_app(nullptr)==2);
    }
    int step(unsigned now,int x=-1,int y=-1,int key=0,int down=0,int buttons=0,int dpad=0,int lx=0,int ly=0) {
        f.deltaMs=now-f.nowMs; f.nowMs=now;
        f.touchX=x; f.touchY=y;
        api.keyCount=key!=0;
        api.keys[0]={uint8_t(key),0,uint8_t(down),0};
        api.pad={1,unsigned(buttons),uint8_t(dpad),int8_t(lx),int8_t(ly),0,0,{}};
        f.left=f.top=f.right=f.bottom=0;
        video.videoFlags=0;
        int rc=addon::core_app(&f);
        if (video.videoFlags&CELER_APP_VIDEO_SWAP) current^=1;
        return rc;
    }
    int row(unsigned now) {
        int x,y,k,d,b,p,u,v;
        if (std::scanf("%d%d%d%d%d%d%d%d",&x,&y,&k,&d,&b,&p,&u,&v)!=8) return -1;
        return step(now,x,y,k,d,b,p,u,v);
    }
};
}
#ifndef C3D_APP_HARNESS
int main(int argc,char** argv) {
    bool legacy=argc>1;
    HostApp host(legacy);
    if (int rc=host.step(0)) return rc;
    unsigned n=0;
    const bool verify=std::getenv("C3D_VERIFY_RETAINED") && !legacy;
    if (verify) addon::scale=addon::maxScale;
    for (;;) {
        int rc=host.row((++n*1000+29)/30);
        if (rc<0) break;
        if (rc) return rc;
        if (!legacy && !(host.video.videoFlags&CELER_APP_VIDEO_SWAP)) return 8;
        if (legacy && host.f.bottom!=600) return 9;
        if (verify) {
            // Repaint exactly this pose, then restore both history buffers.
            static uint8_t saved[sizeof(addon::arena)];
            static uint16_t reference[1024*600];
            std::memcpy(saved,addon::arena,sizeof(saved));
            CelerScreen screen{reference,1024,1024,600,addon::scale,2,nullptr,nullptr};
            if (!core_frame(addon::arena,0,&screen)) return 10;
            std::memcpy(addon::arena,saved,sizeof(saved));
            if (std::memcmp(reference,fb[current^1],sizeof(reference))) {
                std::fprintf(stderr,"APP1 retained frame mismatch at %u\n",n);
                return 11;
            }
        }
    }
    return std::fwrite(fb[legacy ? 0 : current^1],1,sizeof(fb[0]),stdout)!=sizeof(fb[0]);
}
#endif
