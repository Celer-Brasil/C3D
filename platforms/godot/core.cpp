// Perfil com texturas, animacao e comportamento compilado por cena.
#ifdef C3D_ALPHA_TEXTURES
// Masked faces cannot fall back to a flat opaque fill when the UV pool fills.
#define C3D_TEXTURE_TRIS (kTris < 2048 ? kTris : 2048)
#else
#define C3D_TEXTURE_TRIS 1024
#endif
#define C3D_VERTEX_RGB
#define C3D_MIPMAPS
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#define C3D_PIXEL_SCALE
#define C3D_STRIP_HEIGHT 4
#define C3D_DITHER_SKY
// Duas passagens: campos especificos da cena antes de State, metodos em core_step.
#include "runtime.h"
#include "terrain.h"
#include "gate.h"
#include "combat.h"
#include "puppet.h"
#include "grade.h"
#define C3D_DECLARE_STATE
#include "behaviors.inc"
#undef C3D_DECLARE_STATE
#ifdef C3D_PREVIEW
#include "../desktop/host.h"
#else
// CLRN enumera os simbolos por endereco. Manter o contrato de c3d.js
// mesmo quando GCC separa core_frame dos demais por frequencia estimada.
extern "C" {
__attribute__((no_reorder)) uint32_t core_set(void*, int32_t, int32_t);
__attribute__((no_reorder)) uint32_t core_get(void*, int32_t, int32_t);
__attribute__((no_reorder)) uint32_t core_frame(void*, int32_t, CelerScreen*);
__attribute__((no_reorder)) uint32_t core_slide(void*, int32_t, int32_t);
__attribute__((no_reorder)) uint32_t core_sight(void*, int32_t, int32_t);
__attribute__((no_reorder)) uint32_t core_step(void*, int32_t, int32_t);
}
#include "../../engine.cpp"
#endif
#ifdef C3D_BIOME
#include "biome.h"
#endif
constexpr unsigned arenaKB = 896 + (c3d::kTris > 4000 ? 128 : 0)
    + (c3d::kTris > 5000 ? ((c3d::kTris - 5000) * 100 + 1023) / 1024 : 0)
#ifdef C3D_WIDE_BODIES
    + 64
#endif
#ifdef C3D_STATIC_LAYER
    + 600
#endif
#ifdef C3D_SWAY
    + 384
#endif
#ifdef C3D_DENSE_SWAY
    + 256 + (c3d::kBlades > 10000 ? ((c3d::kBlades - 10000) * 56 + 1023) / 1024 : 0)
#endif
    ;
static_assert(c3d::kArena <= arenaKB * 1024, "Arena maior que a reserva de build.py");

// Slots contiguos depois dos objetos permanentes, sem recarregar o pacote.
struct GDRegion { int mesh; Vec pos, center; float endSquared; };

#ifdef C3D_GRID_ACTORS
// Visibility requested by the tree, independent of the last view.
static ObjectMask gridRequested;
#endif

#ifdef C3D_TERRAIN
#if defined(C3D_TERRAIN_WORDS)
static unsigned terrainVisible[C3D_TERRAIN_WORDS];
#elif defined(C3D_WIDE_TERRAIN)
static uint64_t terrainVisible;
#else
static unsigned terrainVisible;
#endif
#endif
#ifdef C3D_GRID_FIRST
// APP1 generates these ranges as a guaranteed minimum, unlike an author's
// Visibility Range. Spend unused capacity on the closest visible terrain.
template<unsigned N>
static bool selectGrid(State& s, const GDRegion (&regions)[N], bool (&active)[N]) {
    if (!s.pack) return false;
    // The selector charges source faces. Only the triangles surviving
    // clipping and culling occupy the downstream raster batches.
#ifdef C3D_GRID_SOURCE_TRIANGLES
    constexpr int sourceLimit = C3D_GRID_SOURCE_TRIANGLES;
#else
    constexpr int sourceLimit = kTris;
#endif
    int left = sourceLimit / 2, right = sourceLimit / 2, slots = kObjects - C3D_GRID_FIRST;
#ifdef C3D_GRID_ACTORS
    ObjectMask visible = gridRequested;
    unsigned owner[C3D_GRID_FIRST] = {};
    for (int actor : gridActorSlots) {
        const ObjectMask bit = ObjectMask(1) << actor;
        if (!(visible & bit) || s.object[actor].mesh < 0) continue;
        float nearest = 0;
        for (unsigned i = 0; i < N; ++i) {
            const Vec d = s.object[actor].pos - regions[i].center;
            const float square = dot(d, d);
            if (!i || square < nearest) {
                nearest = square;
                owner[actor] = i + 1;
            }
        }
        visible &= ~bit;
    }
#endif
    auto charge = [&](int id) {
        if (unsigned(id) >= s.pack->meshes) return false;
        const Mesh& m = s.pack->mesh[id];
        left -= int(m.splitFace);
        right -= int(m.faces - m.splitFace);
        return left >= 0 && right >= 0;
    };
    for (int i = 0; i < C3D_GRID_FIRST; ++i) {
#ifdef C3D_GRID_ACTORS
        if (owner[i]) continue;
#endif
        const int id = s.object[i].mesh;
        if (id >= 0 && !charge(id)) return false;
    }
    // core_frame sets the projection later. Use this frame's APP1 viewport
    // on the first draw too. Keep per-sector scratch off the worker stack.
    const Frustum view(1024, 600, 300, 1024 * s.focal);
    static float distance[N];
    for (unsigned i = 0; i < N; ++i) {
        const auto& r = regions[i];
        if (unsigned(r.mesh) >= s.pack->meshes) return false;
        float radius = s.pack->mesh[r.mesh].radius;
        active[i] = false;
        distance[i] = -1;
#ifdef C3D_TERRAIN
#ifdef C3D_TERRAIN_WORDS
        const unsigned index = terrainIndices[i];
        if (!(terrainVisible[index >> 5] & (1u << (index & 31)))) continue;
#else
        if (!(terrainVisible & terrainBits[i])) continue;
#endif
        radius *= terrainScales[i];
#endif
        if (view.outside(toView(s, r.pos), radius)) continue;
        const Vec d = r.center - s.eye;
        const float square = dot(d, d);
        distance[i] = square < r.endSquared ? 0 : max(0.001f, root(square) - radius);
    }
    // Reserve both worker batches for a sector and its actors together.
    // Stop at the first gap. Submit in source order to keep depth ties stable.
    while (slots--) {
        unsigned best = N;
        for (unsigned i = 0; i < N; ++i)
            if (distance[i] >= 0 && (best == N || distance[i] < distance[best])) best = i;
        if (best == N || !charge(regions[best].mesh)) break;
#ifdef C3D_GRID_ACTORS
        ObjectMask actors = 0;
        for (int actor : gridActorSlots) {
            if (owner[actor] != best + 1) continue;
            if (!charge(s.object[actor].mesh)) break;
            actors |= ObjectMask(1) << actor;
        }
        if (left < 0 || right < 0) break;
        visible |= actors;
#endif
        active[best] = true;
        distance[best] = -1;
    }
#ifdef C3D_GRID_ACTORS
#ifdef C3D_RETAIN_STRIPS
    s.damage.moved |= s.visibleMask ^ visible;
#endif
    s.visibleMask = visible;
#endif
    return true;
}
#endif

template<unsigned N>
static bool selectRegions(void* scratch, int slot, const GDRegion (&regions)[N]) {
    State& s = state(scratch);
#ifdef C3D_GRID_FIRST
    static bool active[N];
    if (!selectGrid(s, regions, active)) return false;
#endif
#ifdef C3D_SWAY
    if (s.sway.mask && s.sway.follow >= 0) s.sway.regions = slot;
#ifdef C3D_OCEAN
    if (s.ocean.active) s.sway.regions = slot;
#endif
#endif
    for (const auto& region : regions) {
#ifdef C3D_GRID_FIRST
        if (!active[&region - regions]) continue;
#else
        const Vec d = region.center - s.eye;
        if (dot(d, d) >= region.endSquared) continue;
#endif
        if (slot >= kObjects) return false;
        auto& o = s.object[slot];
#if defined(C3D_GRID_FIRST) && defined(C3D_RETAIN_STRIPS)
        s.damage.full |= o.mesh != region.mesh || o.pos.x != region.pos.x ||
                         o.pos.y != region.pos.y || o.pos.z != region.pos.z;
#endif
        if (o.mesh != region.mesh && !core_set(scratch, SetMesh | (slot << 8), region.mesh)) return false;
#ifdef C3D_TERRAIN
        o.scale = terrainScales[&region - regions];
#endif
        o.pos = region.pos;
#ifdef C3D_DECALS
        s.layers[slot] = regionLayers[&region - regions];
#endif
        ++slot;
    }
#if defined(C3D_GRID_FIRST) && defined(C3D_RETAIN_STRIPS)
    if (slot < kObjects && s.object[slot].mesh >= 0) s.damage.full = true;
#endif
    for (; slot < kObjects; ++slot) s.object[slot].mesh = -1;
    return true;
}

#ifdef C3D_LIGHT_CACHE_VERTS
// A reserva e reutilizada entre cenas. A camera pode mudar sem recalcular as cores.
static void cacheStatic(State& s, ObjectMask mask) {
    size_t used = 0;
    for (unsigned i = 0; i < kObjects; ++i) {
        if (!(mask & (ObjectMask(1) << i))) continue;
        used += cacheLighting<true>(s, i, s.lighting + used/sizeof(Lit), sizeof(s.lighting) - used);
    }
}
#endif

// Circulos de personagens com mascaras compativeis. O outro corpo nao e empurrado.
static inline void separate(Vec& pos, const Vec& other, float distance) {
    const float dx = pos.x - other.x, dy = pos.y - other.y;
    const float d2 = dx*dx + dy*dy;
    if (d2 >= distance*distance) return;
    if (d2 < 1e-12f) { pos.x = other.x + distance; return; }
    const float k = distance / root(d2);
    pos.x = other.x + dx*k;
    pos.y = other.y + dy*k;
}

// Plano horizontal do Godot em metros. Subpassos evitam saltar caixas finas.
template<class Contacts>
static inline void moveActor(void* scratch, Object& o, float radius, float dx, float dy, Contacts contacts) {
    const float distance = root(dx*dx + dy*dy);
    const int steps = max(1, ceilInt(min(64.0f, distance * 2.0f / radius)));
    const float scale = 1.0f / max(float(steps), distance * 2.0f / radius);
    const float limit = 127.99f - radius;
    for (int n = 0; n < steps; ++n) {
        Vec pos{o.pos.x + dx*scale, o.pos.y + dy*scale, o.pos.z};
        contacts(pos);
        slideCircle(state(scratch), radius, pos.x, pos.y);
        o.pos.x = clamp(pos.x, -limit, limit);
        o.pos.y = clamp(pos.y, -limit, limit);
    }
}

#ifdef C3D_WARM_LAYER
// Projetar sem executar scripts, mover personagens ou apresentar um quadro.
// SetReset conserva a reserva da unica cena que usa estes dois caches.
static uint32_t primeLayer(void* scratch, int scale) {
    State& s = state(scratch);
    CelerScreen target{};
    target.w = target.stride = 1024;
    target.h = 600;
    target.arg = scale;
    const bool ready = core_frame(scratch, 0, &target) && s.layerReady && s.sway.ready;
    s.screen = nullptr;
    core_set(scratch, SetReset, 0);
    s.scripts.cached = ready;
    return core_set(scratch, SetPack, kArena) != 0;
}
#endif

// Sexta entrada CLRN. O codigo gerado compartilha os objetos do rasterizador.
extern "C" uint32_t core_step(void* scratch, int32_t ms, int32_t axes) {
    [[maybe_unused]] auto& s = state(scratch);
    [[maybe_unused]] uint32_t sound = 0;
    [[maybe_unused]] const auto setVisible = [&](int slot, bool show) {
        if (s.slotVisible(slot) != show) {
            s.visibleMask ^= ObjectMask(1) << slot;
            // A ocupacao anterior da malha ja consta em shown[].
        }
    };
    // O bit 16 do passo transporta uma borda de acao, sem perder precisao nos eixos.
    [[maybe_unused]] bool actionTap = ms >= 0 && (ms & 65536);
    [[maybe_unused]] const float dt = clamp(ms < 0 ? 0 : int(ms & 65535), 0, 200) * 0.001f;
    [[maybe_unused]] float axisX = int16_t(axes) / 32767.0f;
    [[maybe_unused]] float axisZ = int16_t(axes >> 16) / 32767.0f;
#include "behaviors.inc"
    return 1;
}

#if !defined(C3D_PREVIEW) && !defined(C3D_APP1)
// CLRN faz link sem libc/libgcc. O compilador emite estas duas operacoes
// ao zerar grafos e comparar contadores de 64 bits em RV32.
extern "C" void* memset(void* ptr, int value, __SIZE_TYPE__ count) {
    auto* dst = static_cast<volatile unsigned char*>(ptr);
    while (count--) *dst++ = static_cast<unsigned char>(value);
    return ptr;
}

extern "C" int __ucmpdi2(uint64_t a, uint64_t b) {
    const uint32_t ah = a >> 32, bh = b >> 32;
    if (ah != bh) return ah < bh ? 0 : 2;
    const uint32_t al = a, bl = b;
    return al == bl ? 1 : al < bl ? 0 : 2;
}
#endif
