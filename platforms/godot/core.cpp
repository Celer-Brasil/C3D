// Perfil com texturas, animacao e comportamento compilado por cena.
#define C3D_TEXTURE_TRIS 1024
#define C3D_VERTEX_RGB
#define C3D_MIPMAPS
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#define C3D_PIXEL_SCALE
#define C3D_DITHER_SKY
// Duas passagens: campos especificos da cena antes de State, metodos em core_step.
#include "runtime.h"
#define C3D_DECLARE_STATE
#include "behaviors.inc"
#undef C3D_DECLARE_STATE
#ifdef C3D_PREVIEW
#include "../desktop/host.h"
#else
#include "../../engine.cpp"
#endif
#ifdef C3D_STATIC_LAYER
static_assert(c3d::kArena <= (896+600) * 1024, "Reserve 128 KiB para models.bin");
#else
static_assert(c3d::kArena <= 896 * 1024, "Reserve 128 KiB para models.bin");
#endif

#ifdef C3D_LIGHT_CACHE_VERTS
// A reserva e reutilizada entre cenas. A camera pode mudar sem recalcular as cores.
static void cacheStatic(State& s, uint32_t mask) {
    size_t used = 0;
    for (unsigned i = 0; i < kObjects; ++i) {
        if (!(mask & (1u << i))) continue;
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
    const float limit = 31.99f - radius;
    for (int n = 0; n < steps; ++n) {
        const auto coord = [limit](float f) {
            return uint32_t(floorInt(clamp(f,-limit,limit)*1024.0f + 0.5f)) & 65535;
        };
        Vec pos{o.pos.x + dx*scale, o.pos.y + dy*scale, o.pos.z};
        contacts(pos);
        const uint32_t spot = coord(pos.x) | (coord(pos.y) << 16);
        const uint32_t moved = core_slide(scratch, toInt(radius*1000.0f + 0.5f), int32_t(spot));
        o.pos.x = clamp(spotX(moved), -limit, limit);
        o.pos.y = clamp(spotY(moved), -limit, limit);
    }
}

// Sexta entrada CLRN. O codigo gerado compartilha os objetos do rasterizador.
extern "C" uint32_t core_step(void* scratch, int32_t ms, int32_t axes) {
    [[maybe_unused]] auto& s = state(scratch);
    [[maybe_unused]] uint32_t sound = 0;
    [[maybe_unused]] const auto setVisible = [&](int slot, bool show) {
        if (s.slotVisible(slot) != show) {
            s.visibleMask ^= 1u << slot;
            s.valid = 0;
        }
    };
    [[maybe_unused]] const float dt = clamp(int(ms), 0, 200) * 0.001f;
    [[maybe_unused]] const float axisX = int16_t(axes) / 32767.0f;
    [[maybe_unused]] const float axisZ = int16_t(axes >> 16) / 32767.0f;
#include "behaviors.inc"
    return 1;
}
