#pragma once
#include "../../ordered.h"
#include "celer_app.h"

namespace c3d::ordered {
// APP1 bridge for direct RGB panels. A single view owns the swap.
// The caller paints the frame around the viewport on both initial pages.
struct AppView {
    CelerVideoExt ext{};
    CelerScreen screen{};
    CelerIO* io = nullptr;
    uint16_t* page = nullptr;
    bool acquire(CelerAppFrame* f, void* scratch, unsigned bytes, int x, int y, int w, int h) {
        if (!scratch || bytes < sizeof(CelerIO) || f->bytes < sizeof(CelerAppFrameVideo) ||
            x < 0 || y < 0 || w <= 0 || h <= 0 || w > f->width-x || h > f->height-y) return false;
        auto* v = reinterpret_cast<CelerAppFrameVideo*>(f);
        if (v->videoAbi != CELER_APP_VIDEO_V1 || !v->acquireFb) return false;
        uint32_t flags = 0;
        int32_t stride = 0;
        page = v->acquireFb(v->videoCtx,&stride,&flags);
        if (!page || stride < f->width || !(flags & CELER_APP_VIDEO_DIRECT)) return false;
        auto& jobs = v->audio.touch.assets.jobs;
        io = static_cast<CelerIO*>(scratch);
        io->magic = CELER_IO_V1;
        io->size = sizeof(*io);
        io->ctx = jobs.ctx;
        io->forkFrame = jobs.forkFrame;
        io->joinFrame = jobs.joinFrame;
        ext.base.size = sizeof(ext);
        ext.base.ctx = v->videoCtx;
        ext.scratchSize = bytes;
        ext.work = v->videoWork;
        int mode = CELER_SCREEN_SWAP | CELER_SCREEN_VIDEO;
        if (flags & CELER_APP_VIDEO_RETAINED) mode |= CELER_SCREEN_RETAINED;
        screen = {page+y*stride+x,stride,w,h,0,mode,nullptr,&ext};
        return true;
    }
    void present(CelerAppFrame* f, bool pipeline = false) {
        *io = {};
        reinterpret_cast<CelerAppFrameVideo*>(f)->videoFlags =
            CELER_APP_VIDEO_SWAP | (pipeline ? CELER_APP_VIDEO_PIPELINE : 0u);
    }
};
}
