#pragma once
// Include after the free-camera engine and celer_app.h. Borrow the video and
// job callbacks for this frame only. Older firmware supplies the base canvas.
namespace c3d {
template<class Adapt>
static unsigned drawAppFrame(CelerAppFrame& f, uint8_t* arena, int scale, int dt, Adapt adapt) {
    auto* video=reinterpret_cast<CelerAppFrameVideo*>(&f);
    uint16_t* pixels=f.pixels;
    int stride=f.stride, flags=2;
    CelerVideoExt ext{};
    bool direct=false;
    if (f.bytes>=sizeof(*video) && video->videoAbi==CELER_APP_VIDEO_V1) {
        if (video->acquireFb) {
            uint32_t caps=0;
            int32_t pitch=0;
            auto* back=video->acquireFb(video->videoCtx,&pitch,&caps);
            if (back && pitch>=1024 && (caps&CELER_APP_VIDEO_DIRECT)) {
                pixels=back; stride=pitch; direct=true;
                flags=1|CELER_SCREEN_SWAP;
                if (caps&CELER_APP_VIDEO_RETAINED) flags|=CELER_SCREEN_RETAINED;
            }
        }
        if (video->videoWork) {
            flags|=CELER_SCREEN_VIDEO;
            ext.base.size=sizeof(ext); ext.base.ctx=video->videoCtx; ext.work=video->videoWork;
        }
    }
    if (!pixels || stride<1024) return 0;
    static_assert(sizeof(CelerIO)<=kStateAt);
    auto& io=*reinterpret_cast<CelerIO*>(arena);
    auto* jobs=reinterpret_cast<CelerAppFrameJobs*>(&f);
    if (f.bytes>=sizeof(*jobs) && jobs->forkFrame && jobs->joinFrame) {
        io.magic=CELER_IO_V1; io.size=sizeof(io); io.ctx=jobs->ctx;
        io.forkFrame=jobs->forkFrame; io.joinFrame=jobs->joinFrame;
    }
    CelerScreen screen{pixels,stride,1024,600,scale,flags,nullptr,ext.work ? &ext : nullptr};
    auto start=f.micros ? f.micros() : 0;
    unsigned result=core_frame(arena,dt,&screen);
    io={};
    if (!result) return 0;
    if (f.micros) adapt(int(f.micros()-start));
    if (direct) video->videoFlags=CELER_APP_VIDEO_SWAP|CELER_APP_VIDEO_PIPELINE;
    else { f.left=f.top=0; f.right=1024; f.bottom=600; }
    return result;
}
} // namespace c3d
