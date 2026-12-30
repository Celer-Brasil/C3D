#define C3D_APP1
// Private raster arena, independent of the Bullet allocator and scene tree.
#include <stdint.h>
#include "model.inc"
#include "../core.cpp"
#if APP_DEFLATE
extern "C" bool unpackBlock(const uint8_t *, unsigned, uint8_t *, unsigned);
#else
#include "../../../core/lz4.inc"
#endif
#include "celer_app.h"
#ifdef C3D_SD_ASSETS
#include "sd_unpack.h"
#endif

alignas(c3d::State) static uint8_t arena[c3d::kArena + modelBytes];
static bool haveBackground;
#ifdef C3D_MESH_COPIES
static void copiesChanged() {
    auto& s = c3d::state(arena);
    s.valid = 0;
#ifdef C3D_RETAIN_STRIPS
    s.damage.moved |= C3D_COPY_MASK;
#endif
}
extern "C" void rasterCopy(int index, int slot, float x, float y, float z
#ifdef C3D_MOVING_COPIES
                           , int rx, int ry, int rz, float scale
#endif
                           ) {
    if (unsigned(index) >= C3D_MESH_COPIES) return;
    auto& c = c3d::copies[index];
    if (c.slot == slot && c.origin.x == x && c.origin.y == y && c.origin.z == z
#ifdef C3D_MOVING_COPIES
        && c.rx == rx && c.ry == ry && c.rz == rz && c.scale == scale
#endif
        ) return;
    c.origin = {x, y, z};
    c.slot = slot;
#ifdef C3D_MOVING_COPIES
    c.rx = rx;
    c.ry = ry;
    c.rz = rz;
    c.scale = scale;
#endif
    copiesChanged();
}
extern "C" void rasterCopyCount(int count) {
    if (count > C3D_MESH_COPIES) count = C3D_MESH_COPIES;
    if (count != c3d::copyCount) copiesChanged();
    c3d::copyCount = count;
}
#endif
#ifdef C3D_PROJECT_OVERLAY
extern "C" float overlayFocal() {
    return c3d::state(arena).zoom * rasterScale;
}
extern "C" bool projectOverlay(float x, float y, float z, float *out) {
    const auto &s = c3d::state(arena);
    auto pos = c3d::toView(s, {-z,-x,y});
    if (pos.z < c3d::kNear) return false;
    float scale = s.zoom * rasterScale / pos.z;
    out[0]=512.f + pos.x*scale;
    out[1]=300.f - pos.y*scale;
    out[2]=scale;
    return true;
}
#endif
#ifdef C3D_GAME_RIG
extern "C" void rasterBone(int r, int j, const float *p) {
    float x=p[0], y=p[1], z=p[2], w=p[3], scale=p[7];
    c3d::Mat m = {{1-2*(y*y+z*z), 2*(x*y+w*z), 2*(x*z-w*y)},
                  {2*(x*y-w*z), 1-2*(x*x+z*z), 2*(y*z+w*x)},
                  {2*(x*z+w*y), 2*(y*z-w*x), 1-2*(x*x+y*y)}, {p[4],p[5],p[6]}};
    m.x=m.x*scale; m.y=m.y*scale; m.z=m.z*scale;
    auto &old = c3d::liveBones[r][j];
    if (__builtin_memcmp(&m, &old, sizeof m) == 0) return;
    old=m;
    auto &s = c3d::state(arena);
#ifdef C3D_RETAIN_STRIPS
    s.damage.moved |= c3d::ObjectMask(1) << rigSlots[r];
#endif
    s.valid=0;
}
#ifndef __riscv
extern "C" bool rigVisible(int r) {
    return (c3d::state(arena).visibleMask & (c3d::ObjectMask(1) << rigSlots[r])) != 0;
}
extern "C" void readJoint(int r, int j, float *xyz) {
    auto p = c3d::state(arena).joint[rigSlots[r]][j].o;
    xyz[0]=-p.y; xyz[1]=p.z; xyz[2]=-p.x;
}
#endif
#endif
#ifdef C3D_RETAIN_STRIPS
// drawWorld sends quantized inputs. Compare them before projection, including
// visibility toggles and newly spawned meshes with a zero initial transform.
static int cameraKeys[6], poseKeys[c3d::kObjects][5];
static c3d::ObjectMask seen;
#endif
#ifdef C3D_DELTA_MODEL
// Mirror spatial.delta_model in the destination arena. No second model,
// allocation, floating-point conversion or change to the C3M reader.
static bool restoreModel(uint8_t *data) {
    const auto *pack = reinterpret_cast<const c3d::Pack *>(data);
    if (modelBytes < 8 || pack->meshes > (modelBytes-8)/sizeof(c3d::Mesh)) return false;
    for (unsigned i=0; i<pack->meshes; ++i) {
        const auto &m = pack->mesh[i];
        if (m.vertAt < 8 + pack->meshes * sizeof(c3d::Mesh) ||
            m.vertAt>m.faceAt || m.faceAt>modelBytes ||
            m.verts>(m.faceAt-m.vertAt)/12 || m.faces>(modelBytes-m.faceAt)/10)
            return false;
        unsigned uv=m.vertAt+12*m.verts;
        auto add=[data](unsigned at, unsigned prev) {
            uint16_t x,y;
            __builtin_memcpy(&x,data+at,2);
            __builtin_memcpy(&y,data+prev,2);
            x=uint16_t(x+y);
            __builtin_memcpy(data+at,&x,2);
        };
        for (unsigned j=1;j<m.verts;++j) {
            for (unsigned k=0;k<6;k+=2) {
                unsigned at=m.vertAt+12*j+k;
                add(at,at-12);
            }
            if (m.faceAt-uv>=4*m.verts) {
                unsigned at=uv+4*j;
                add(at,at-4);
                add(at+2,at-2);
            }
        }
        for (unsigned j=0;j<m.faces;++j) {
            unsigned at=m.faceAt+10*j;
            if (j) add(at,at-10);
            add(at+2,at);
            add(at+4,at);
        }
    }
    return true;
}
#endif
extern "C" bool rasterInit() {
    haveBackground = false;
#ifdef C3D_RETAIN_STRIPS
    seen = 0;
    c3d::state(arena).damage = {};
#endif
    core_set(arena, 0, 0);
    return unpackBlock(model, sizeof model, arena + c3d::kArena, modelBytes) &&
#ifdef C3D_DELTA_MODEL
           restoreModel(arena + c3d::kArena) &&
#endif
           core_set(arena, SetPack, c3d::kArena) && core_step(arena, -1, 0);
}
#ifdef C3D_SCENE_LIGHTS
#ifdef C3D_LIVE_OMNI
static bool lampMoved;
#ifdef C3D_TEST
extern "C" void rasterLampPose(int slot, float *out) {
    auto &lamp = c3d::sceneLights[slot];
    out[0] = -lamp.pos.y;
    out[1] = lamp.pos.z;
    out[2] = -lamp.pos.x;
    out[3] = 1.f / lamp.invRange;
    out[4] = c3d::state(arena).lampPower[slot];
}
#endif
extern "C" void rasterOmni(int slot, float x, float y, float z, float range) {
    auto &lamp = c3d::sceneLights[slot];
    float inv = 1.f / range;
    if (lamp.pos.x == x && lamp.pos.y == y && lamp.pos.z == z && lamp.invRange == inv) return;
    lamp.pos = {x, y, z};
    lamp.invRange = inv;
    lampMoved = true;
}
#endif
// Rebuild the static vertex colors once, even if a script changes several
// lights together. A shadow toggle alone only invalidates the raster.
extern "C" void rasterLights(const float* power, unsigned shadows) {
    auto& s = c3d::state(arena);
    bool relight = false;
#ifdef C3D_LIVE_OMNI
    relight = lampMoved;
    lampMoved = false;
#endif
    for (int i = 0; i < c3d::sceneLightCount; ++i) {
        const float value = power[i] > 0 ? power[i] : 0;
        if (value != s.lampPower[i]) {
            s.lampPower[i] = value;
            relight = true;
        }
    }
    if (!relight && s.lampShadows == shadows) return;
    s.lampShadows = shadows;
#ifdef C3D_RETAIN_STRIPS
    s.damage.full = true;
#endif
#ifdef C3D_LIGHT_CACHE_VERTS
    if (relight) {
        c3d::ObjectMask mask = 0;
        for (int i = 0; i < c3d::kObjects; ++i)
            if (s.object[i].baked) mask |= c3d::ObjectMask(1) << i;
        cacheStatic(s, mask);
    }
#endif
}
#endif
extern "C" bool rasterSet(int k, int v) {
#ifdef C3D_GRID_FIRST
    // The tree uses one visibility bit for the whole grid. Region meshes
    // occupy the tail of the raster slots, including the high 32 bits.
    if (k == SetVisibleMask) {
        auto &s = c3d::state(arena);
        constexpr c3d::ObjectMask bit = c3d::ObjectMask(1) << C3D_GRID_FIRST;
        auto mask = c3d::ObjectMask(uint32_t(v));
#ifdef C3D_TERRAIN
        terrainVisible = uint32_t(v);
        mask |= ~(bit - 1);
#else
        if (mask & bit)
            mask |= ~(bit - 1);
#endif
#ifdef C3D_GRID_ACTORS
        gridRequested = mask;
#else
#ifdef C3D_RETAIN_STRIPS
        s.damage.moved |= s.visibleMask ^ mask;
#endif
        s.visibleMask = mask;
#endif
        s.valid = 0;
        return true;
    }
#endif
#ifdef C3D_RETAIN_STRIPS
    auto &s = c3d::state(arena);
    if (k >= SetEyeX && k <= SetAtZ) {
        int &old = cameraKeys[k - SetEyeX];
        s.damage.full |= old != v;
        old = v;
    } else if (k == SetVisibleMask) {
        auto mask = v == -1 ? ~c3d::ObjectMask(0) : uint32_t(v);
        s.damage.moved |= s.visibleMask ^ mask;
    } else {
        unsigned op = unsigned(k) & 255, slot = unsigned(k) >> 8;
        if (op >= SetXY && op <= SetRoll && slot < c3d::kObjects) {
            int &old = poseKeys[slot][op - SetXY];
            auto bit = c3d::ObjectMask(1) << slot;
            if (!(seen & bit) || old != v)
                s.damage.moved |= bit;
            seen |= bit;
            old = v;
        } else {
            s.damage.full = true;
        }
    }
#endif
    return core_set(arena, k, v) != 0;
}
#if defined(C3D_TEST) && defined(C3D_MOVING_COPIES)
// Read back the pose actually passed to geometry, in C3D coordinates.
extern "C" int rasterCopyPose(int index, float *out) {
    if (unsigned(index) >= unsigned(c3d::copyCount)) return 0;
    const auto &copy = c3d::copies[index];
    auto pose = c3d::copyPose(copy, c3d::state(arena).joint[copy.slot][0]);
    auto put = [&](c3d::Vec v) { *out++ = v.x; *out++ = v.y; *out++ = v.z; };
    put(pose.o);
    put(pose.x);
    put(pose.y);
    put(pose.z);
    return c3d::copyCount;
}
#endif
// Split only on source row boundaries. Each job owns complete output rows,
// including all vertical copies, and both read the same immutable world.
template<int Scale> struct Expansion {
    static constexpr int width = 1024 / Scale;
    const uint16_t (*now)[width];
    uint16_t *pixels;
    int stride, l, t, r, b;

    static void run(void *arg) {
        auto &job = *static_cast<Expansion *>(arg);
        job.draw();
    }
    void draw() const {
        using Pair = uint32_t __attribute__((may_alias));
        for (int y = t; y < b; ++y) {
            for (int j = 0; j < Scale; ++j) {
                auto *row = pixels + (y * Scale + j) * stride;
                if (reinterpret_cast<uintptr_t>(row) & 3) {
                    for (int x = l * Scale; x < r * Scale; ++x)
                        row[x] = now[y][x / Scale];
                    continue;
                }
                auto *dst = reinterpret_cast<Pair *>(row);
                for (int x = l; x < r; ++x) {
                    uint32_t pair = uint32_t(now[y][x]) * 65537u;
                    for (int k = 0; k < Scale / 2; ++k)
                        dst[x * (Scale / 2) + k] = pair;
                }
            }
        }
    }
};

// APP1 retains the composited frame. Compare only the low-resolution world,
// then restore the union of its damage and the UI's before alpha blending.
// Keep the extra memory bounded to 150 KiB. Scale six needs horizontal trim.
template<int Scale>
static uint32_t retained(uint16_t *pixels, int stride, int dt, int *rect) {
    constexpr int w = 1024 / Scale, h = 600 / Scale;
    alignas(4) static uint16_t backgrounds[2][h][w];
    static bool bank;
    auto &now = backgrounds[bank];
    auto &prev = backgrounds[!bank];
    CelerScreen screen{now[0], w, w, h, 1, 2, nullptr, nullptr};
    uint32_t result = core_frame(arena, dt, &screen);
    if (!result)
        return 0;
    bank = !bank;
    int l = rect[0] / Scale, t = rect[1] / Scale;
    int r = (rect[2] + Scale - 1) / Scale, b = (rect[3] + Scale - 1) / Scale;
    if (!haveBackground) {
        l = t = 0;
        r = w;
        b = h;
        haveBackground = true;
    } else {
        for (int y = 0; y < h; ++y) {
            int first = 0;
            while (first < w && now[y][first] == prev[y][first])
                ++first;
            if (first == w)
                continue;
            int end = w;
            while (end > first && now[y][end - 1] == prev[y][end - 1])
                --end;
            if (first < l)
                l = first;
            if (end > r)
                r = end;
            if (y < t)
                t = y;
            if (y >= b)
                b = y + 1;
        }
    }
    rect[0] = l * Scale;
    rect[1] = t * Scale;
    rect[2] = r * Scale;
    rect[3] = b * Scale;
    using Job = Expansion<Scale>;
    Job top{now, pixels, stride, l, t, r, b};
    // A small dirty region costs less to copy locally than to schedule.
    auto *io = reinterpret_cast<CelerIO *>(arena);
    if (l < r && t < b && io->forkFrame && (r - l) * (b - t) * Scale * Scale >= 128 * 1024) {
        Job bottom = top;
        bottom.t = (t + b) / 2;
        if (io->forkFrame(io->ctx, Job::run, &bottom)) {
            top.b = bottom.t;
            top.draw();
            io->joinFrame(io->ctx);
            return result | 128u;
        }
    }
    top.draw();
    return result;
}
#ifdef C3D_TEST
bool forceFullRaster;
#endif
static uint32_t drawFrame(uint16_t *pixels, int stride, int dt, int *rect) {
    if constexpr (rasterScale == 4 || rasterScale == 8) {
#ifdef C3D_TEST
        if (!forceFullRaster)
#endif
            return retained<rasterScale>(pixels, stride, dt, rect);
    }
#ifdef C3D_RETAIN_STRIPS
    auto &s = c3d::state(arena);
    auto &d = s.damage;
    constexpr int rows = rasterScale * c3d::kStrip;
    d.full |= !haveBackground;
#ifdef C3D_TEST
    d.full |= forceFullRaster;
#endif
    for (const auto &o : s.object)
        if (o.mesh >= 0 && (o.clip >= 0 || o.parent >= 0))
            d.full = true;
    // Restore the UI's entire damage before alpha compositing. The display
    // and painter must agree on the exact extent of the restored background.
    d.first = rect[1] / rows;
    d.end = (rect[3] + rows - 1) / rows;
    if (!d.full && !d.moved && d.first >= d.end) {
        for (auto &t : s.ticks) t = 0;
        return 1;
    }
    CelerScreen screen{pixels, stride, 1024, 600, rasterScale, 2, nullptr, nullptr};
    uint32_t result = core_frame(arena, dt, &screen);
    rect[0] = 0;
    rect[1] = d.first * rows;
    rect[2] = 1024;
    rect[3] = d.end * rows;
    haveBackground = result && !s.dropped && !s.batch[0].fallback && !s.batch[1].fallback;
    d = {};
    return result;
#else
    rect[0] = rect[1] = 0;
    rect[2] = 1024;
    rect[3] = 600;
    CelerScreen screen{pixels, stride, 1024, 600, rasterScale, 2, nullptr, nullptr};
    return core_frame(arena, dt, &screen);
#endif
}

// Reuse the engine's geometry and strip workers. The IO prefix belongs to
// this private arena and borrows the optional APP1 callbacks for one tick.
extern "C" uint32_t rasterDraw(CelerAppFrame *frame, int *rect, uint32_t *ticks) {
#ifdef C3D_GRID_FIRST
    // Re-evaluate distance ranges after APP1 has supplied this frame's eye.
    if (!core_step(arena, 0, 0))
        return 0;
#endif
#ifdef CELER_APP_JOBS_V1
    static_assert(sizeof(CelerIO) <= c3d::kStateAt);
    auto *io = reinterpret_cast<CelerIO *>(arena);
    if (frame->bytes >= sizeof(CelerAppFrameJobs)) {
        auto *jobs = reinterpret_cast<CelerAppFrameJobs *>(frame);
        if (jobs->forkFrame && jobs->joinFrame) {
            io->magic = CELER_IO_V1;
            io->size = sizeof(CelerIO);
            io->ctx = jobs->ctx;
            io->forkFrame = jobs->forkFrame;
            io->joinFrame = jobs->joinFrame;
        }
    }
#endif
    uint32_t result = drawFrame(frame->pixels, frame->stride, frame->deltaMs, rect);
#ifdef CELER_APP_JOBS_V1
    *io = {};
#endif
    if (ticks)
        for (int i = 0; i < 3; ++i)
            ticks[i] = c3d::state(arena).ticks[i];
    return result;
}
#ifdef __riscv
// The medlow libgcc helper accesses an absolute lookup table. APP1 moves
// after linking, so count trailing zeroes without any static addresses.
extern "C" __attribute__((used)) int __ctzdi2(uint64_t v) {
    uint32_t x = uint32_t(v);
    int n = 0;
    if (!x) {
        x = uint32_t(v >> 32);
        n = 32;
    }
    if (!x)
        return 64;
    while (!(x & 1)) {
        x >>= 1;
        ++n;
    }
    return n;
}
#endif
