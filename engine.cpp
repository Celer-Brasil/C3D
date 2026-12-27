/**
 * @file engine.cpp
 * @brief Celer 3D: nucleo nativo (CLRN) da biblioteca 3D da Guition S31.
 *
 * Desenha malhas articuladas com z-buffer sobre um fundo pre-renderizado
 * que tem profundidade propria, ou sobre um ceu em degrade com camera livre.
 * Com fundo, so refaz os blocos de 16x8 pixels que algum objeto tocou.
 * O mundo usa metros, Z para cima e giro em torno de Z.
 */
#include <stdint.h>
#include <stddef.h>
#include "platforms/celeros/celer_io.h"
#include "platforms/celeros/celer_screen.h"

namespace c3d {

constexpr int kMaxW = 1024, kMaxH = 600, kStrip = 8, kTile = 16;
constexpr int kStrips = (kMaxH + kStrip - 1) / kStrip;
#ifndef C3D_BG_WIDTH
#define C3D_BG_WIDTH 800
#define C3D_BG_HEIGHT 600
#endif
constexpr int kBgW = C3D_BG_WIDTH, kBgH = C3D_BG_HEIGHT;
static_assert(kBgW > 0 && kBgW <= kMaxW && kBgH > 0 && kBgH <= kMaxH, "Fundo invalido");
constexpr int kObjects = 24, kBones = 24, kLights = 6, kSolids = 96;
#ifndef C3D_MAX_TRIANGLES
#define C3D_MAX_TRIANGLES 4000
#endif
constexpr int kTris = C3D_MAX_TRIANGLES, kRefs = kTris * 6, kVerts = 2048;
static_assert(kTris > 0 && kTris <= 65536 && !(kTris & 1), "Indice de lote invalido");
constexpr float kNear = 0.4f;      // plano de corte e escala do 1/z
constexpr float kDepth = 65535.0f * kNear;

// Uma unidade de compilacao: a configuracao do app vale para todas as etapas.
#include "core/math.inc"
#include "core/state.inc"
#include "core/room.inc"
#include "core/projection.inc"
#include "core/animation.inc"
#include "core/geometry.inc"
#include "core/raster.inc"

} // namespace c3d
using namespace c3d;

enum {
    SetReset = 0, SetPack, SetRoom, SetView, SetSkyTop, SetSkyBottom, SetFade, SetAmbient,
    SetEyeX = 8, SetEyeY, SetEyeZ, SetAtX, SetAtY, SetAtZ, SetFocal, SetFog,
    SetLightX = 16, SetLightY, SetLightZ, SetLightColor, SetLightPower,
    SetMesh = 32, SetXY, SetZ, SetYaw, SetPitch, SetRoll, SetClip, SetTime, SetSpeed, SetShadow, SetTint, SetParent, SetScale,
    SetFogFar = 60, SetCropY, SetOnly,
    SetSolids = 63, SetSolid = 64 // 64 a 67: x0, y0, x1, y1 do retangulo i
};

/** key = operacao | indice << 8. Distancias em milimetros, angulos em 1/65536
 *  de volta, tempos em ms, cores 0xRRGGBB. Devolve 0 quando recusa. */
extern "C" uint32_t core_set(void* scratch, int32_t key, int32_t value) {
    State& s = state(scratch);
    const int op = key & 255, i = key >> 8;
    const auto colour = [](int32_t v) {
        const auto linear = [](int c) { const float f = float(c) * (1.0f/255.0f); return f * f; };
        return Vec{linear(v >> 16 & 255), linear(v >> 8 & 255), linear(v & 255)};
    };
    const float metres = float(value) * 0.001f;
    if (op == SetReset) {
        for (int k = 0; k < 256; ++k) s.gamma[k] = root(float(k) * (1.0f/255.0f));
        for (Object& o : s.object) o.mesh = -1;
        for (Light& l : s.light) l.r = l.g = l.b = 0;
        s.pack = nullptr; s.room = nullptr; s.view = nullptr;
        s.fade = 256; s.fadeDone = -1; s.cropY = 0; s.only = -1; s.solids = 0; s.valid = s.slot = 0;
        s.focal = 1.2f; s.fogFar = 0; s.fog = {0,0,0}; s.ambient = {0.2f,0.2f,0.2f};
        s.skyTop = 0; s.skyBottom = 0; s.eye = {0,-5,2}; s.target = {0,0,1};
        aim(s);
        return kArena;
    }
    if (op == SetPack || op == SetRoom) {
        const auto* at = static_cast<uint8_t*>(scratch) + value;
        s.view = nullptr; s.valid = 0;
        if (op == SetPack) {
            const auto* p = reinterpret_cast<const Pack*>(at);
            s.pack = p->magic == kPackMagic ? p : nullptr;
            for (Object& o : s.object) o.mesh = -1;
            return s.pack ? p->meshes : 0;
        }
        const auto* r = reinterpret_cast<const Room*>(at);
        s.room = r->magic == kRoomMagic && r->w && r->w <= kBgW && r->h && r->h <= kBgH ? r : nullptr;
        return s.room ? r->views : 0;
    }
    if (op >= SetEyeX && op <= SetAtZ) {
        (&(op < SetAtX ? s.eye : s.target).x)[(op - SetEyeX) % 3] = metres;
        if (op == SetAtZ && !s.view) aim(s);
        return 1;
    }
    if (op >= SetLightX && op <= SetLightPower) {
        if (i < 0 || i >= kLights) return 0;
        Light& l = s.light[i];
        if (op <= SetLightZ) (&l.pos.x)[op - SetLightX] = metres;
        else if (op == SetLightColor) { const Vec c = colour(value); l.r = c.x; l.g = c.y; l.b = c.z; }
        else { l.r *= metres; l.g *= metres; l.b *= metres; }
        return 1;
    }
    if (op >= SetSolid && op < SetSolid + 4) {
        if (i < 0 || i >= kSolids) return 0;
        s.solid[i][op - SetSolid] = metres;
        return 1;
    }
    switch (op) {
        case SetSolids: s.solids = clamp(int(value), 0, kSolids); return 1;
        case SetView: return uint32_t(openView(s, value));
        case SetSkyTop: s.skyTop = uint32_t(value); return 1;
        case SetSkyBottom: s.skyBottom = uint32_t(value); return 1;
        case SetFade: s.fade = clamp(int(value), 0, 256); return 1;
        case SetAmbient: s.ambient = colour(value); return 1;
        case SetFocal: s.focal = metres; return 1;
        case SetFog: s.fog = colour(value); return 1;
        case SetFogFar: s.fogFar = metres; return 1;
        // Primeira linha do fundo mostrada por um alvo mais baixo que ele.
        case SetCropY: s.cropY = clamp(int(value), 0, kBgH); s.valid = 0; return 1;
        // Desenhar apenas um objeto (vitrine de inventario), ou -1.
        case SetOnly: s.only = value; s.valid = 0; return 1;
        default: break;
    }
    if (i < 0 || i >= kObjects) return 0;
    Object& o = s.object[i];
    switch (op) {
        case SetMesh:
            if (value >= 0 && (!s.pack || uint32_t(value) >= s.pack->meshes || s.pack->mesh[value].bones > kBones)) return 0;
            o.mesh = value; o.clip = o.oldClip = -1; o.parent = -1; o.bone = 0; o.pos = {0,0,0};
            o.yaw = o.pitch = o.roll = 0; o.scale = o.speed = 1; o.time = o.oldTime = o.blend = o.shadow = 0; o.tint = 0;
            return 1;
        case SetXY: o.pos.x = float(int16_t(value)) * (1.0f/256.0f); o.pos.y = float(value >> 16) * (1.0f/256.0f); return 1;
        case SetZ: o.pos.z = metres; return 1;
        case SetYaw: o.yaw = value; return 1;
        case SetPitch: o.pitch = value; return 1;
        case SetRoll: o.roll = value; return 1;
        case SetClip: // clipe | transicao em ms << 8
            o.oldClip = o.clip; o.oldTime = o.time;
            o.clip = value & 255; o.time = 0;
            o.blendLength = float(value >> 8) * 0.001f;
            o.blend = o.oldClip >= 0 ? o.blendLength : 0;
            return 1;
        case SetTime: o.time = metres; return 1;
        case SetSpeed: o.speed = metres; return 1;
        case SetShadow: o.shadow = metres; return 1;
        case SetTint: o.tint = value; return 1;
        case SetParent: // objeto | osso << 8, ou -1. O pai precisa ter indice menor.
            if (value >= 0 && ((value & 255) >= i || (value >> 8) >= kBones)) return 0;
            o.parent = value < 0 ? -1 : value & 255; o.bone = value < 0 ? 0 : value >> 8;
            return 1;
        case SetScale: o.scale = max(metres, 0.001f); return 1;
        default: return 0;
    }
}

/** 0 triangulos, 1 blocos refeitos, 2 descartes, 3-6 ciclos de pose,
 *  geometria, pintura e total, 7 coordenadas de tela do objeto i. */
extern "C" uint32_t core_get(void* scratch, int32_t key, int32_t) {
    const State& s = state(scratch);
    const int op = key & 255, i = key >> 8;
    if (op == 0) return uint32_t(s.visible);
    if (op == 1) return uint32_t(s.tiles);
    if (op == 2) return uint32_t(s.dropped);
    if (op >= 3 && op <= 6) return s.ticks[op - 3];
    if (op == 7 && i >= 0 && i < kObjects && s.object[i].mesh >= 0) {
        const Vec v = toView(s, s.object[i].pos);
        if (v.z < kNear || s.w <= 0) return 0xffffffffu;
        const int x = clamp(int(float(s.w)*0.5f + v.x / v.z * s.zoom), 0, 4095), y = clamp(int(middleY(s) - v.y / v.z * s.zoom), 0, 4095);
        return uint32_t(y << 16 | x);
    }
    return 0xffffffffu;
}

/** Entrada de System.nativeScreen. a0 = tempo desde o quadro anterior em ms. */
extern "C" uint32_t core_frame(void* scratch, int32_t ms, CelerScreen* screen) {
    State& s = state(scratch);
    const uint32_t start = cycles();
    if (!s.pack || screen->w > kMaxW || screen->h > kMaxH || (screen->w & 15)) return 0;
    if (s.view && (screen->w > int(s.room->w) || screen->h + s.cropY > int(s.room->h))) return 0;
    if (s.w != screen->w || s.h != screen->h) s.valid = 0;
    s.w = screen->w; s.h = screen->h; s.screen = screen;
    // Fundo: a distancia focal vale para a largura cheia. Livre: para o alvo.
    s.zoom = s.focal * float(s.view ? int(s.room->w) : s.w);
    s.bias = s.view != nullptr;
    tones(s);
    animate(s, float(clamp(int(ms), 0, 200)) * 0.001f);

    const bool swapped = screen->flags & CELER_SCREEN_SWAP;
    const bool kept = swapped ? (screen->flags & CELER_SCREEN_RETAINED) != 0 : !(screen->flags & 2);
    // valid conta quadros desta cena: cada buffer precisa de uma pintura cheia.
    const bool full = !kept || s.valid < (swapped ? 2 : 1);
    s.valid = min(s.valid + 1, 2);
    const int strips = (s.h + kStrip - 1) / kStrip;
    auto* io = static_cast<CelerIO*>(scratch);
    const bool forks = io->magic == CELER_IO_V1 && io->size > CELER_IO_BASE_SIZE && io->forkFrame;

    // Do mais perto para o mais longe: o z-buffer descarta cedo o resto.
    float depth[kObjects];
    s.shownCount = 0;
    for (int i = 0; i < kObjects; ++i) {
        if (s.object[i].mesh < 0) continue;
        pose(s, i);
        if (s.only >= 0 && s.only != i) continue;
        const float z = toView(s, s.joint[i][0].o).z;
        int k = s.shownCount++;
        for (; k && depth[k-1] > z; --k) { depth[k] = depth[k-1]; s.order[k] = s.order[k-1]; }
        depth[k] = z;
        s.order[k] = uint8_t(i);
    }
    Share share[2] = {{&s, 0}, {&s, 1}};
    const uint32_t posed = cycles();
    const bool pair = forks && io->forkFrame(io->ctx, geometry, &share[1]);
    geometry(&share[0]);
    if (pair) io->joinFrame(io->ctx);
    else geometry(&share[1]);
    s.visible = s.batch[0].visible + s.batch[1].visible;
    s.dropped = s.batch[0].dropped + s.batch[1].dropped;
    s.tiles = 0;

    if (swapped) s.slot ^= 1;
    uint64_t* shown = s.shown[s.slot];
    const uint64_t all = ~0ull >> (63 - (s.w - 1) / kTile);
    for (int i = 0; i < strips; ++i) {
        const uint64_t now = s.batch[0].dirty[i] | s.batch[1].dirty[i];
        s.dirty[i] = full ? all : now | shown[i];
        shown[i] = now;
        s.tiles += __builtin_popcountll(s.dirty[i]);
    }
    bin(s);
    const uint32_t ready = cycles();
    Half even{&s, 0}, odd{&s, 1};
    const bool dual = forks && io->forkFrame(io->ctx, paintHalf, &odd);
    paintHalf(&even);
    if (dual) io->joinFrame(io->ctx);
    else paintHalf(&odd);
    const uint32_t end = cycles();
    s.ticks[0] = posed - start; s.ticks[1] = ready - posed; s.ticks[2] = end - ready; s.ticks[3] = end - start;
    if (swapped || (screen->flags & CELER_SCREEN_VIDEO)) celer_video_rows(screen, 0, uint32_t(s.h));
    return 1u | (dual ? 2u : 0u) | (swapped ? 4u : 0u) | (full ? 8u : 0u);
}

/** Pontos do piso viajam em um inteiro: x | y << 16, em 1/1024 m (+-32 m). */
static inline float spotX(int32_t v) { return float(int16_t(v)) * (1.0f/1024.0f); }
static inline float spotY(int32_t v) { return float(v >> 16) * (1.0f/1024.0f); }

/** Tira um circulo de raio `radius` mm de dentro dos retangulos. */
extern "C" uint32_t core_slide(void* scratch, int32_t radius, int32_t spot) {
    const State& s = state(scratch);
    float x = spotX(spot), y = spotY(spot);
    const float r = float(radius) * 0.001f;
    for (int pass = 0; pass < 2; ++pass) for (int i = 0; i < s.solids; ++i) {
        const float* q = s.solid[i];
        const float nx = upper(q[0], lower(x, q[2])), ny = upper(q[1], lower(y, q[3]));
        const float dx = x - nx, dy = y - ny, d = dx*dx + dy*dy;
        if (d >= r*r) continue;
        if (d > 1e-8f) { const float k = r / root(d); x = nx + dx*k; y = ny + dy*k; continue; }
        const float a = x - q[0], b = q[2] - x, c = y - q[1], e = q[3] - y, m = lower(lower(a, b), lower(c, e));
        if (m == a) x = q[0] - r; else if (m == b) x = q[2] + r; else if (m == c) y = q[1] - r; else y = q[3] + r;
    }
    return uint32_t(floorInt(x * 1024.0f + 0.5f) & 0xffff) | uint32_t(floorInt(y * 1024.0f + 0.5f)) << 16;
}

/** 1 se nenhum retangulo corta o segmento entre dois pontos. */
extern "C" uint32_t core_sight(void* scratch, int32_t from, int32_t to) {
    const State& s = state(scratch);
    const float at[2] = {spotX(from), spotY(from)}, way[2] = {spotX(to) - at[0], spotY(to) - at[1]};
    for (int i = 0; i < s.solids; ++i) {
        float a = 0, b = 1;
        bool hit = true;
        for (int k = 0; k < 2 && hit; ++k) {
            const float lo = s.solid[i][k], hi = s.solid[i][k+2];
            if (size(way[k]) < 1e-6f) { hit = at[k] >= lo && at[k] <= hi; continue; }
            const float inv = 1.0f / way[k], t0 = (lo - at[k]) * inv, t1 = (hi - at[k]) * inv;
            a = upper(a, lower(t0, t1)); b = lower(b, upper(t0, t1));
            hit = a <= b;
        }
        if (hit) return 0;
    }
    return 1;
}
