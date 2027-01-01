#pragma once
#include "celer_app.h"

namespace c3d {
// Both HP workers read the same snapshot as the LP. Draw src between
// begin and finish. Only swap buffers after finish, even on a late reply.
struct SwarmStep {
    const CelerAgent *src;
    CelerAgent *dst;
    unsigned n, split, batch;
    uint32_t ticket;
    bool dual;
    CelerSwarmGrid grid;

    static CelerAppFrameSwarm* extension(CelerAppFrame* f) {
        if (f->bytes < sizeof(CelerAppFrameSwarm)) return nullptr;
        auto* lp = reinterpret_cast<CelerAppFrameSwarm*>(f);
        return lp->swarmAbi == CELER_APP_SWARM_V1 && lp->submit && lp->take && lp->stop ? lp : nullptr;
    }
    static void second(void* ctx) {
        auto& job = *static_cast<SwarmStep*>(ctx);
        celerSwarmRange(&job.grid, job.src, job.split, job.n, job.dst + job.split);
    }
    bool begin(CelerAppFrame* f, const CelerAgent* from, CelerAgent* to, unsigned count, unsigned requested) {
        if (!from || !to || from == to || !count || count > CELER_SWARM_MAX) return false;
        src = from; dst = to; n = count;
        auto* lp = extension(f);
        batch = requested > CELER_SWARM_BATCH ? unsigned(CELER_SWARM_BATCH) : requested;
        if (batch > n) batch = n;
        ticket = batch && lp ? lp->submit(lp->swarmCtx, src, n, batch) : 0;
        if (!ticket) batch = 0;
        // The LP builds its own spatial index. For a complete offload
        // build an HP index only on the rare late-result fallback.
        if (batch == n) { dual = false; return true; }
        celerSwarmIndex(&grid, src, n);
        split = (batch + n) / 2;
        auto* jobs = reinterpret_cast<CelerAppFrameJobs*>(f);
        dual = n-batch > 1 && f->bytes >= sizeof(*jobs) && jobs->forkFrame &&
               jobs->joinFrame && jobs->forkFrame(jobs->ctx, second, this);
        celerSwarmRange(&grid, src, batch, dual ? split : n, dst + batch);
        if (dual) jobs->joinFrame(jobs->ctx);
        return true;
    }
    unsigned finish(CelerAppFrame* f) {
        auto* lp = extension(f);
        if (ticket && lp && lp->take(lp->swarmCtx, ticket, dst, batch)) return batch;
        if (batch == n && batch) celerSwarmIndex(&grid, src, n);
        if (batch) celerSwarmRange(&grid, src, 0, batch, dst);
        return 0;
    }
};

// Probe a larger block only after a run of on-time replies. A missed
// deadline costs a serial retry, so back off faster than we grow.
struct SwarmBudget {
    unsigned limit, streak;
    void reset(unsigned n) { limit = (n+2)/3; streak = 0; }
    void feedback(unsigned submitted, unsigned used) {
        if (!submitted) return;
        if (!used) {
            limit = submitted - (submitted+5)/6;
            if (!limit) limit = 1;
            streak = 0;
        } else if (++streak == 8) {
            streak = 0;
            limit = used+8 > CELER_SWARM_BATCH ? unsigned(CELER_SWARM_BATCH) : used+8;
        }
    }
};
}
