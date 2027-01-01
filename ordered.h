#pragma once
/** @file ordered.h
 *  @brief C3D para cenas com ordem de profundidade conhecida.
 *  Duas listas procedurais, projecao em perspectiva e saida RGB565.
 */
#include <stddef.h>
#include "core/math.h"
#include "platforms/celeros/celer_io.h"
#include "platforms/celeros/celer_screen.h"

namespace c3d::ordered {
constexpr int maxWidth = 1024, maxHeight = 600;
struct Point { int x, y; };
struct Camera {
    int w, h, horizon;
    float lens, cameraX, cameraY;
    Point at(float px, float py, float p) const {
        return {int(w*0.5f + (px-cameraX)*p), int(horizon + (cameraY-py)*p)};
    }
    // O chamador envia apenas geometria diante do plano proximo.
    Point project(Vec v) const { return at(v.x,v.z,lens/v.y); }
};

#include "core/ordered.inc"

struct Band {
    const Geometry* lists; // fundo e frente
    Raster raster;
    uint32_t* bounds;
    int height;
    bool simd, fromBottom;
};
static inline int claimStrip(uint32_t* bounds, bool fromBottom) {
    uint32_t cur = __atomic_load_n(bounds, __ATOMIC_RELAXED);
    for (;;) {
        const uint32_t lo = cur & 0xffffu, hi = cur >> 16;
        if (lo >= hi) return -1;
        const uint32_t next = fromBottom ? ((hi - 1u) << 16) | lo : (hi << 16) | (lo + 1u);
        if (__atomic_compare_exchange_n(bounds, &cur, next, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED))
            return int(fromBottom ? hi - 1u : lo);
    }
}
static void paintBand(void* arg) {
    Band& b = *static_cast<Band*>(arg);
    b.raster.vector = b.simd && hart() == 1;
    auto& r = b.raster;
    constexpr int strip = Geometry::strip;
    const uint32_t fullMask = ~0u >> (32 - (unsigned(r.screen->w) >> 5));
    for (;;) {
        const int s = claimStrip(b.bounds, b.fromBottom);
        if (s < 0) break;
        r.top = s * strip;
        r.bottom = min(b.height, (s + 1) * strip);
        if (r.rows) {
            for (int y = r.top; y < r.bottom; y++) r.begin(y);
            r.closed = 0;
            for (int half = 2; half--;) {
                const auto& g = b.lists[half];
                r.drawFront(g.prims,g.refs + g.first[s],g.first[s+1] - g.first[s]);
                if (r.closed == fullMask) break;
            }
            for (int y = r.top; y < r.bottom; y++) r.flush(y);
        } else for (int half = 0; half < 2; ++half) {
            const auto& g = b.lists[half];
            for (unsigned i = g.first[s]; i < g.first[s+1]; ++i) r.draw(g.prims[g.refs[i] >> 16]);
        }
    }
}
enum Profile { Direct, Fill, Copy, Single, Dual };
struct Stats {
    unsigned triangles, ticks, geometry;
    bool dual, fill, copied, vectors, reuse, swapped, dropped, sram;
};

/** Uma instancia por alvo. A cena emite em duas tarefas independentes
 *  via paint(Geometry&, bool front). Fundo antes da frente no resultado.
 *  A memoria de dados e exclusiva, com CIO1 nos primeiros 128 bytes. */
template<int Width = maxWidth, int Height = maxHeight>
struct Renderer {
    static_assert(Width > 0 && Width <= maxWidth && !(Width & 31) && Height > 0 && Height <= maxHeight);
    // A copia DMA e o historico das duas paginas nunca coexistem.
    static constexpr size_t history = 2*Height*sizeof(Raster::Row) + 2*Geometry::strip*sizeof(Raster::Work);
    static constexpr size_t dmaBytes = Width*Height*2;
    static constexpr size_t listOffset = 128 + (dmaBytes > history ? dmaBytes : history);
    static constexpr size_t bytes = listOffset + 2*sizeof(Geometry);
    unsigned balanced = 0, slot = 0, valid = 0;
    int split = 0;
    template<class Scene>
    Stats render(void* scratch, CelerScreen* screen, Scene& scene, unsigned profile,
                 int clearY, uint16_t clearColor) {
        if (!screen || profile > Dual) return {};
        auto* ext = celer_video_ext(screen);
        if (ext && ext->scratchSize < bytes) return {};
        const int w = screen->w, h = screen->h;
        if (!scratch || !screen->px || w <= 0 || w > Width || (w & 31) || h <= 0 ||
            h > Height || screen->stride < w || clearY < 0 || clearY > h) return {};
        const unsigned start = ticks();
        bool sram = false;
        auto* io = static_cast<CelerIO*>(scratch);
        auto* video = celer_video(screen);
        unsigned caps = video && video->submit ? video->caps : 0;
        scene.ppa = false;
        if (profile == Fill && (caps & CELER_VIDEO_FILL)) {
            CelerVideoOp op{CELER_VIDEO_FILL, 0, uint16_t(clearY), uint16_t(w),
                            uint16_t(h-clearY), 0, 0, 0, 0, swap565(clearColor)};
            scene.ppa = video->submit(video->ctx, &op);
        }
        const bool dma = profile == Copy && (caps & CELER_VIDEO_COPY);
        CelerScreen target = *screen;
        if (dma) {
            target.px = reinterpret_cast<uint16_t*>(static_cast<uint8_t*>(scratch) + 128);
            target.stride = w;
        }
        // 0 = direto, 1 = PPA, 2 = DMA2D, 3 = escalar em um nucleo,
        // 4 = dois nucleos escalares (isola o efeito do SIMD).
        // O corte segue o tempo de cada nucleo no quadro anterior. O historico
        // de trechos e por linha, entao a faixa pode mudar de dono.
        const unsigned key = (w*1024 + h) * 16 + profile * 2 + scene.ppa + 1;
        if (key != balanced) {
            balanced = key;
            valid = 0;
        }
        auto* lists = reinterpret_cast<Geometry*>(static_cast<uint8_t*>(scratch) + listOffset);
        // Projecao tambem em dois nucleos: o fundo de um lado, a frente do outro.
        const bool pair = profile != Single && io->magic == CELER_IO_V1 && io->size >= sizeof(CelerIO)
            && io->forkFrame && io->joinFrame;
        struct Build { const Scene* scene; Geometry* lists; } build{&scene,lists};
        auto buildBack = [](void* arg) {
            auto& b = *static_cast<Build*>(arg);
            b.scene->paint(b.lists[0],false);
        };
        const bool ahead = pair && io->forkFrame(io->ctx,buildBack,&build);
        scene.paint(lists[1],true);
        if (ahead) io->joinFrame(io->ctx);
        else buildBack(&build);
        if (lists[0].dropped || lists[1].dropped) {
            valid = 0;
            Stats failure{};
            failure.dropped = true;
            return failure;
        }
        const unsigned built = ticks();
        const unsigned stripCount = unsigned(h + Geometry::strip - 1) / Geometry::strip;
        uint32_t bounds = stripCount << 16;
        Band upper{lists,{&target,0,0,false},&bounds,h,profile < 3,false};
        Band lower{lists,{&target,0,0,false},&bounds,h,profile < 3,true};
        // Um historico para cada buffer do painel, que alternam a cada quadro.
        // Cada buffer contem a imagem de duas apresentacoes atras. Nunca
        // guardamos o ponteiro de tela. DMA2D reutiliza a mesma scratch.
        const bool track = profile == Direct && (screen->flags & CELER_SCREEN_SWAP);
        const bool reuse = track && valid == 2 && (screen->flags & CELER_SCREEN_RETAINED);
        if (profile <= 1) {
            auto* rows = reinterpret_cast<Raster::Row*>(static_cast<uint8_t*>(scratch) + 128);
            upper.raster.rows = lower.raster.rows = rows + slot*Height;
            auto* work = reinterpret_cast<Raster::Work*>(rows + 2*Height);
            // VID1 estendido: duas faixas na RAM interna, uma por tarefa.
            if (ext && ext->work) {
                auto* hot = ext->work(video->ctx,2*Geometry::strip*sizeof(Raster::Work));
                sram = hot != nullptr;
                if (hot) work = static_cast<Raster::Work*>(hot);
            }
            upper.raster.work = work;
            lower.raster.work = work + Geometry::strip;
            slot ^= 1;
            upper.raster.retained = lower.raster.retained = reuse;
        }
        valid = track ? min(valid+1, 2) : 0;
        Band* worker = hart() == 1 ? &upper : &lower;
        Band* owner = worker == &upper ? &lower : &upper;
        const bool dual = pair && io->forkFrame(io->ctx,paintBand,worker);
        paintBand(owner);
        if (dual) io->joinFrame(io->ctx);
        bool copied = false;
        if (dma) {
            CelerVideoOp op{CELER_VIDEO_COPY,0,0,uint16_t(w),uint16_t(h),128,
                            uint16_t(w),uint16_t(w),uint16_t(h),0};
            copied = video->submit(video->ctx,&op);
            if (copied) celer_video_rows(screen,0,0);
            else for (int row = 0; row < h; ++row)
                for (int i = 0; i < w; ++i)
                    screen->px[row * screen->stride + i] = target.px[row * w + i];
        }
        const bool swapped = bool(screen->flags & CELER_SCREEN_SWAP);
        if (swapped) screen->flags |= CELER_SCREEN_PIPELINE;
        return {lists[0].triangles + lists[1].triangles, ticks()-start, built-start,
                dual, scene.ppa, copied, bool(upper.raster.vectors + lower.raster.vectors),
                reuse, swapped,
                false, sram};
    }
};
} // namespace c3d::ordered
