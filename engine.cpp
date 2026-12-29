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
#include "core/math.h"
#if defined(C3D_MIPMAPS) && !defined(C3D_TEXTURE_TRIS)
#error "C3D_MIPMAPS requer C3D_TEXTURE_TRIS"
#endif
#if defined(C3D_REFLECTIONS) && !defined(C3D_SHADERS)
#error "C3D_REFLECTIONS requer C3D_SHADERS"
#endif
#if defined(C3D_WATER_RANGE) && !defined(C3D_SHADERS)
#error "C3D_WATER_RANGE requer C3D_SHADERS"
#endif
#ifdef C3D_SHADERS
#include "core/water.h"
#endif
#include "platforms/celeros/celer_io.h"
#include "platforms/celeros/celer_screen.h"

namespace c3d {

#ifndef C3D_STRIP_HEIGHT
#define C3D_STRIP_HEIGHT 8
#endif
#ifndef C3D_MAX_WIDTH
#define C3D_MAX_WIDTH 1024
#endif
static_assert(C3D_MAX_WIDTH > 0 && C3D_MAX_WIDTH <= 1024 && C3D_MAX_WIDTH % 16 == 0);
constexpr int kMaxW = C3D_MAX_WIDTH, kMaxH = 600, kStrip = C3D_STRIP_HEIGHT, kTile = 16;
static_assert(kStrip == 4 || kStrip == 8);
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
#ifndef C3D_MAX_VERTICES
#define C3D_MAX_VERTICES 2048
#endif
constexpr int kTris = C3D_MAX_TRIANGLES, kRefs = kTris * 6, kVerts = C3D_MAX_VERTICES;
static_assert(kVerts > 0 && kVerts <= 2048, "Limite de vertices invalido");
static_assert(kTris > 0 && kTris <= 65536 && !(kTris & 1), "Indice de lote invalido");
constexpr float kNear = 0.4f;      // plano de corte e escala do 1/z
constexpr float kDepth = 65535.0f * kNear;

// Uma unidade de compilacao: a configuracao do app vale para todas as etapas.
#include "core/state.inc"
static inline int tileWidth(const State& s) {
#ifdef C3D_PIXEL_SCALE
    if (s.pixelScale > 1) return 8; // Ate 512 colunas nos 64 bits de cada faixa.
#else
    (void)s;
#endif
    return kTile;
}
#include "core/room.inc"
#include "core/projection.inc"
#include "core/animation.inc"
#include "core/lighting.inc"
#ifdef C3D_SHADERS
#ifdef C3D_SHADER_FILE
#include C3D_SHADER_FILE
#endif
#include "core/shaders.inc"
#endif
#include "core/geometry.inc"
#include "core/raster.inc"
#ifdef C3D_REFLECTIONS
#include "core/reflection.inc"
#endif
#include "core/scale.inc"

} // namespace c3d
using namespace c3d;

enum {
    SetReset = 0, SetPack, SetRoom, SetView, SetSkyTop, SetSkyBottom, SetFade, SetAmbient,
    SetEyeX = 8, SetEyeY, SetEyeZ, SetAtX, SetAtY, SetAtZ, SetFocal, SetFog,
    SetLightX = 16, SetLightY, SetLightZ, SetLightColor, SetLightPower,
    SetDirectionX, SetDirectionY, SetDirectionZ, SetConeInner, SetConeOuter, SetLightKind,
    SetMesh = 32, SetXY, SetZ, SetYaw, SetPitch, SetRoll, SetClip, SetTime, SetSpeed, SetShadow, SetTint, SetParent, SetScale, SetCacheLighting,
    SetPlayback = 46, SetTextures, SetShader, SetShaderColor, SetShaderAccent, SetShaderSpeed,
    SetUniform = 52, // 52..55
    SetReflection = 56, SetRipple, SetReflectionMesh, SetLod,
    SetFogFar = 60, SetCropY, SetOnly,
    SetSolids = 63, SetSolid = 64, // 64 a 67: x0, y0, x1, y1 do retangulo i
    SetMipmaps = 68, SetVisibleMask, SetNavCounts, SetNavMin, SetNavMax, SetNavCorner
};

/** key = operacao | indice << 8. Distancias em milimetros, angulos em 1/65536
 *  de volta, tempos em ms, cores 0xRRGGBB. Devolve 0 quando recusa. */
extern "C" uint32_t core_set(void* scratch, int32_t key, int32_t value) {
    State& s = state(scratch);
    const int op = key & 255, i = key >> 8;
    // A camera pode orbitar sem mudar a luz difusa de uma malha estatica.
    if (op == SetReset || op == SetPack || op == SetFade || op == SetAmbient ||
        op == SetFogFar || (op >= SetLightX && op <= SetLightKind))
        for (auto& o : s.object) o.baked = nullptr;
    const auto colour = [](int32_t v) {
        const auto linear = [](int c) { const float f = float(c) * (1.0f/255.0f); return f * f; };
        return Vec{linear(v >> 16 & 255), linear(v >> 8 & 255), linear(v & 255)};
    };
    const float metres = float(value) * 0.001f;
    if (op == SetReset) {
#ifdef C3D_STATIC_LAYER
        s.layerMask = 0;
        s.layerReady = s.layerWriting = false;
#endif
#ifdef C3D_SCRIPT_STATE
        s.scripts.ready = false;
#endif
        s.culled = 0;
#ifdef C3D_LOD
        s.lodCount = s.savedFaces = 0;
#endif
        for (int k = 0; k < 256; ++k) s.gamma[k] = root(float(k) * (1.0f/255.0f));
        for (Object& o : s.object) o.mesh = -1;
        for (Light& l : s.light) l = {};
#ifdef C3D_SHADERS
        initRipples(s);
        clearWater(s,-1);
        for (Batch& b : s.batch) b.shaded = 0;
#endif
#ifdef C3D_TEXTURE_TRIS
        s.textures = true;
#ifdef C3D_MIPMAPS
        s.mipmaps = true;
        for (Batch& b : s.batch) b.minified = 0;
#endif
        for (Batch& b : s.batch) b.mapped = b.fallback = 0;
#endif
#ifdef C3D_SCALE_OFFSET
        s.scaled = false;
#endif
#ifdef C3D_PIXEL_SCALE
        s.pixelScale = 1;
        s.trimX = 0;
#endif
#ifdef C3D_NAVIGATION
        s.navWalls = s.navCorners = 0;
#endif
        s.pack = nullptr; s.room = nullptr; s.view = nullptr;
        s.fade = 256; s.fadeDone = -1; s.cropY = 0; s.visibleMask = ~0u; s.solids = 0; s.valid = s.slot = 0;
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
            s.pack = (p->magic == kPackMagic || p->magic == kTextureMagic) ? p : nullptr;
            // Recusar o pacote inteiro em vez de cortar uma malha no meio.
            if constexpr (kVerts < 2048) {
                if (s.pack) for (uint32_t i = 0; i < p->meshes; ++i)
                    if (p->mesh[i].verts > kVerts) { s.pack = nullptr; break; }
            }
#ifdef C3D_SHADERS
            clearWater(s,-1);
#endif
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
    if (op >= SetLightX && op <= SetLightKind) {
        if (i < 0 || i >= kLights) return 0;
        Light& l = s.light[i];
        if (op <= SetLightZ) (&l.pos.x)[op - SetLightX] = metres;
        else if (op == SetLightColor) { const Vec c = colour(value); l.r = c.x; l.g = c.y; l.b = c.z; }
        else if (op == SetLightPower) {
            if (value < 0) return 0;
            l.r *= metres; l.g *= metres; l.b *= metres;
        } else if (op == SetLightKind) {
            if (value < PointLight || value > SpotLight) return 0;
            if (value != PointLight) {
                if (dot(l.direction,l.direction) < 1e-12f) return 0;
                l.direction = unit(l.direction);
            }
            l.kind = value;
        } else {
            // Direcao e cossenos em milionesimos. Sem trigonometria por vertice.
            const float v = float(value) * 1e-6f;
            if (op <= SetDirectionZ) (&l.direction.x)[op - SetDirectionX] = v;
            else {
                if (value < 0 || value > 1000000) return 0;
                (op == SetConeInner ? l.inner : l.outer) = v;
                l.invWidth = l.inner > l.outer ? 1.0f / (l.inner - l.outer) : 0;
            }
        }
        return 1;
    }
#ifdef C3D_NAVIGATION
    if (op == SetNavCounts) {
        if (i < 0 || i > kSolids || value < 0 || value > 32) return 0;
        s.navWalls = i; s.navCorners = value;
        return 1;
    }
    if (op >= SetNavMin && op <= SetNavCorner) {
        if (i < 0 || i >= (op == SetNavCorner ? s.navCorners : s.navWalls)) return 0;
        auto* dst = op == SetNavCorner ? s.navCorner[i] : s.navWall[i] + (op == SetNavMax ? 2 : 0);
        dst[0] = int16_t(value); dst[1] = int16_t(value >> 16);
        return 1;
    }
#endif
    if (op >= SetSolid && op < SetSolid + 4) {
        if (i < 0 || i >= kSolids) return 0;
        s.solid[i][op - SetSolid] = metres;
        return 1;
    }
    switch (op) {
#ifdef C3D_LIGHT_CACHE_VERTS
        case SetCacheLighting: {
            size_t used = 0;
            uint32_t count = 0;
            for (unsigned j = 0; j < kObjects; ++j) {
                const auto n = cacheLighting(s, j, s.lighting + used,
                                              sizeof(s.lighting) - used*sizeof(Lit));
                used += n/sizeof(Lit);
                if (n) ++count;
            }
            return count;
        }
#endif
#ifdef C3D_TEXTURE_TRIS
        case SetTextures: s.textures = value != 0; return 1;
#ifdef C3D_MIPMAPS
        case SetMipmaps: s.mipmaps = value != 0; return 1;
#endif
#endif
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
        case SetOnly:
            if (value >= kObjects) return 0;
            s.visibleMask = value < 0 ? ~0u : 1u << value;
            s.valid = 0;
            return 1;
        case SetVisibleMask:
            static_assert(kObjects <= 32);
            s.visibleMask = uint32_t(value);
            s.valid = 0;
            return 1;
        default: break;
    }
    if (i < 0 || i >= kObjects) return 0;
    Object& o = s.object[i];
#ifdef C3D_LOD
    if (op == SetLod) {
        // ID da malha (12 bits), limiar em pixels/metro (12) e margem (7).
        if (o.mesh < 0 || value < -1) return 0;
        const int id = value & 4095, below = (value >> 12) & 4095;
        if (value >= 0) {
            if (!below || uint32_t(id) >= s.pack->meshes) return 0;
            const auto& fine = s.pack->mesh[o.mesh];
            const auto& coarse = s.pack->mesh[id];
            if (coarse.bones > fine.bones || coarse.faces >= fine.faces) return 0;
        }
        o.lodMesh = value < 0 ? -1 : id;
        o.lodBelow = uint16_t(below);
        o.lodMargin = uint8_t(value >> 24);
        o.reduced = false;
        return 1;
    }
#endif
#ifdef C3D_SHADERS
    if (op >= SetShader && op < SetUniform+4) {
        if (o.mesh < 0 || !setShader(o,op-SetShader,value)) return 0;
        if (op == SetShader) clearWater(s,i);
        return 1;
    }
    if (op == SetRipple)
        return o.mesh >= 0 && o.shader.id == Water && addImpact(s,i,uint32_t(value));
#ifdef C3D_REFLECTIONS
    if (op == SetReflectionMesh) {
        if (o.mesh < 0 || value < -1 || (value >= 0 && (uint32_t(value) >= s.pack->meshes ||
            s.pack->mesh[value].bones > s.pack->mesh[o.mesh].bones))) return 0;
        o.reflectionMesh = value;
        return 1;
    }
    if (op == SetReflection) {
        if (o.mesh < 0 || o.shader.id != Water || value < 0 || value > 1000) return 0;
        if (value || s.mirror.slot == i) {
            s.mirror.slot = value ? i : -1;
            s.mirror.strength = (value*32 + 500)/1000;
        }
        return 1;
    }
#endif
#endif
    if (op >= SetMesh && op <= SetScale && op != SetShadow) o.baked = nullptr;
    switch (op) {
        case SetMesh:
            if (value >= 0 && (!s.pack || uint32_t(value) >= s.pack->meshes || s.pack->mesh[value].bones > kBones)) return 0;
            o.mesh = value; o.clip = o.oldClip = -1; o.parent = -1; o.bone = 0; o.pos = {0,0,0};
            o.mode = o.oldMode = AsPacked;
#ifdef C3D_LOD
            o.lodMesh = -1;
            o.reduced = false;
#endif
#ifdef C3D_REFLECTIONS
            o.reflectionMesh = -1;
#endif
#ifdef C3D_SHADERS
            o.shader.id = 0;
            clearWater(s,i);
#endif
            o.yaw = o.pitch = o.roll = 0; o.scale = o.worldScale = o.speed = 1; o.time = o.oldTime = o.blend = o.shadow = 0; o.tint = 0;
            return 1;
        case SetXY: o.pos.x = float(int16_t(value)) * (1.0f/256.0f); o.pos.y = float(value >> 16) * (1.0f/256.0f); return 1;
        case SetZ: o.pos.z = metres; return 1;
        case SetYaw: o.yaw = value; return 1;
        case SetPitch: o.pitch = value; return 1;
        case SetRoll: o.roll = value; return 1;
        case SetClip: // clipe | transicao em ms << 8
            if (value < 0 || o.mesh < 0 || uint32_t(value & 255) >= s.pack->mesh[o.mesh].clips) return 0;
            o.oldMode = o.mode; o.mode = AsPacked;
            o.oldClip = o.clip; o.oldTime = o.time;
            o.clip = value & 255; o.time = 0;
            o.blendLength = float(value >> 8) * 0.001f;
            o.blend = o.oldClip >= 0 ? o.blendLength : 0;
            return 1;
        case SetPlayback:
            if (value < AsPacked || value > PingPong) return 0;
            o.mode = uint8_t(value); return 1;
        case SetTime: if (value < 0) return 0; o.time = metres; return 1;
        case SetSpeed: if (value < 0) return 0; o.speed = metres; return 1;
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
 *  geometria, pintura e total, 7 coordenadas de tela, 8 objetos com luz em cache,
 *  9 tempo do clipe, 10-12 materiais, 13-15 reflexo, 16 intersecao com plano XY,
 *  17 objetos no LOD reduzido, 18 faces de entrada economizadas, 19 fora da camera,
 *  20 triangulos com textura reduzida, 21 limite de esquinas,
 *  22 mascara de esquinas visiveis a partir de um ponto em mm. */
extern "C" uint32_t core_get(void* scratch, int32_t key, int32_t value) {
    const State& s = state(scratch);
    const int op = key & 255, i = key >> 8;
#ifdef C3D_NAVIGATION
    if (op == 21) return 32;
    if (op == 22) {
        // Mesmos eixos de separacao de navigation.js, inclusive a folga de 1 mm.
        const int x = int16_t(value), y = value >> 16;
        uint32_t mask = 0;
        for (int j = 0; j < s.navCorners; ++j) {
            const int u = s.navCorner[j][0], v = s.navCorner[j][1];
            const float dx = u-x, dy = v-y;
            bool clear = true;
            for (int k = 0; k < s.navWalls; ++k) {
                const auto* q = s.navWall[k];
                const int l = q[0]+1, t = q[1]+1, r = q[2]-1, b = q[3]-1;
                if ((x<l && u<l) || (x>r && u>r) || (y<t && v<t) || (y>b && v>b)) continue;
                if (size((l+r-2*x)*dy-(t+b-2*y)*dx) <= (r-l)*size(dy)+(b-t)*size(dx)) {
                    clear = false;
                    break;
                }
            }
            if (clear) mask |= 1u << j;
        }
        return mask;
    }
#endif
    if (op == 8) {
        uint32_t n = 0;
        for (const auto& o : s.object) if (o.baked) ++n;
        return n;
    }
    if (op == 0) return uint32_t(s.visible);
    if (op == 1) return uint32_t(s.tiles);
    if (op == 2) return uint32_t(s.dropped);
    if (op == 19) return s.culled;
#ifdef C3D_MIPMAPS
    if (op == 20) return uint32_t(s.batch[0].minified + s.batch[1].minified);
#else
    if (op == 20) return 0;
#endif
#ifdef C3D_LOD
    if (op == 17) return s.lodCount;
    if (op == 18) return s.savedFaces;
#endif
    if (op == 16) {
        // Pixel local do ultimo alvo. Dois campos de 15 bits reservam o
        // retorno 0xffffffff para raios paralelos e pontos fora do alcance.
        int x = i & 1023, y = i >> 10;
#ifdef C3D_PIXEL_SCALE
        if (!s.valid) return 0xffffffffu;
        if (x >= s.w*s.pixelScale-2*s.trimX) return 0xffffffffu;
        x = (x+s.trimX)/s.pixelScale; y /= s.pixelScale;
#endif
#ifdef C3D_SCALE_OFFSET
        if (s.scaled) { x /= 2; y /= 2; }
#endif
        if (!s.valid || i < 0 || x >= s.w || y >= s.h || !(s.zoom > 0)) return 0xffffffffu;
        const Vec ray = s.fwd + s.right*((float(x)+0.5f-0.5f*s.w)/s.zoom)
                               + s.up*((middleY(s)-float(y)-0.5f)/s.zoom);
        if (size(ray.z) < 1e-6f) return 0xffffffffu;
        const float distance = (float(value)*0.001f-s.eye.z)/ray.z;
        if (distance < kNear) return 0xffffffffu;
        const Vec hit = s.eye+ray*distance;
        const int a = toInt(hit.x*512 + 16384.5f), b = toInt(hit.y*512 + 16384.5f);
        if (hit.x < -32 || hit.y < -32 || a >= 32768 || b >= 32768) return 0xffffffffu;
        return uint32_t(a | b<<15);
    }
#ifdef C3D_REFLECTIONS
    if (op == 13) return uint32_t(s.mirror.tris);
    if (op == 14) return uint32_t(s.mirror.dropped);
    if (op == 15) return s.mirror.ticks;
#else
    if (op >= 13 && op <= 15) return 0;
#endif
#ifdef C3D_SHADERS
    if (op == 12) return uint32_t(s.batch[0].shaded + s.batch[1].shaded);
#else
    if (op == 12) return 0;
#endif
#ifdef C3D_TEXTURE_TRIS
    if (op == 10) return uint32_t(s.batch[0].mapped + s.batch[1].mapped);
    if (op == 11) return uint32_t(s.batch[0].fallback + s.batch[1].fallback);
#else
    if (op == 10 || op == 11) return 0;
#endif
    if (op >= 3 && op <= 6) return s.ticks[op - 3];
    if (op == 9 && i >= 0 && i < kObjects && s.object[i].mesh >= 0)
        return uint32_t(toInt(s.object[i].time * 1000.0f + 0.5f));
    if (op == 7 && i >= 0 && i < kObjects && s.object[i].mesh >= 0) {
        const Vec v = toView(s, s.object[i].pos);
        if (v.z < kNear || s.w <= 0) return 0xffffffffu;
        const int x = clamp(int(float(s.w)*0.5f + v.x / v.z * s.zoom), 0, 4095), y = clamp(int(middleY(s) - v.y / v.z * s.zoom), 0, 4095);
#ifdef C3D_SCALE_OFFSET
        if (s.scaled) return uint32_t(y << 17 | x << 1);
#endif
#ifdef C3D_PIXEL_SCALE
        return uint32_t(y*s.pixelScale) << 16 | uint32_t(max(0,x*s.pixelScale-s.trimX));
#else
        return uint32_t(y << 16 | x);
#endif
    }
    return 0xffffffffu;
}

#ifdef C3D_STATIC_LAYER
// Somente para cameras imoveis certificadas pelo exportador. A primeira
// passagem guarda o cenario inteiro. As demais repintam os blocos dos atores.
static void prepareLayer(State& s, CelerIO* io) {
    if (!s.layerMask) return;
    if (s.w != 512 || s.h != 300 || s.view) {
        s.layerReady = false;
        return;
    }
    if (!s.layerReady) {
        const int total = s.shownCount;
        uint8_t order[kObjects];
        s.shownCount = 0;
        for (int i = 0; i < total; ++i) {
            order[i] = s.order[i];
            if (s.layerMask & (1u << order[i])) s.order[s.shownCount++] = order[i];
        }
        buildGeometry(s,io);
        s.shownCount = total;
        for (int i = 0; i < total; ++i) s.order[i] = order[i];
        if (s.batch[0].dropped || s.batch[1].dropped) {
            s.layerMask = 0;
            return;
        }
        bin(s);
        for (int row = 0; row*kStrip < s.h; ++row) s.dirty[row] = ~0ull;
        s.layerWriting = true;
        Half even{&s,0,s.work}, odd{&s,1,s.work+1};
        const bool pair = io && io->forkFrame(io->ctx,paintHalf,&odd);
        paintHalf(&even);
        if (pair) io->joinFrame(io->ctx);
        else paintHalf(&odd);
        s.layerWriting = false;
        s.layerReady = true;
    }
    int n = 0;
    for (int i = 0; i < s.shownCount; ++i)
        if (!(s.layerMask & (1u << s.order[i]))) s.order[n++] = s.order[i];
    s.shownCount = n;
}
#endif

/** Entrada de System.nativeScreen. a0 = tempo desde o quadro anterior em ms. */
extern "C" uint32_t core_frame(void* scratch, int32_t ms, CelerScreen* screen) {
    State& s = state(scratch);
    const uint32_t start = cycles();
    if (!s.pack || screen->w <= 0 || screen->h <= 0 || screen->w > kMaxW || screen->h > kMaxH || (screen->w & 15)) return 0;
    if (s.view && (screen->w > int(s.room->w) || screen->h + s.cropY > int(s.room->h))) return 0;
    CelerScreen* output = screen;
    bool scaled = false;
#ifdef C3D_SCALE_OFFSET
    // Alvo persistente exclusivo deste app, depois de todos os seus dados.
    constexpr uint32_t offset = C3D_SCALE_OFFSET;
    static_assert(offset >= kArena && !(offset & 63));
    auto* video = celer_video_ext(screen);
    CelerScreen small{};
    if (screen->arg == 1 && !s.view && video && video->base.submit &&
        (video->base.caps & CELER_VIDEO_SCALE2) && !(screen->w & 31) && !(screen->h & 1) &&
        offset <= video->scratchSize && uint32_t(screen->w*screen->h/2) <= video->scratchSize-offset) {
        small = *screen;
        small.px = reinterpret_cast<uint16_t*>(static_cast<uint8_t*>(scratch)+offset);
        small.w /= 2; small.h /= 2;
        small.stride = (small.w+31) & ~31;
        if (uint32_t(small.stride*small.h*2) <= video->scratchSize-offset) {
            screen = &small;
            scaled = true;
        }
    }
    if (scaled != s.scaled) s.valid = 0;
    s.scaled = scaled;
#endif
    int factor = 1, width = screen->w;
#ifdef C3D_PIXEL_SCALE
    if (screen->arg > 1) {
        factor = screen->arg;
        if (s.view || (factor != 2 && factor != 4 && factor != 6 && factor != 8) ||
            screen->h % factor) return 0;
        // 1024 nao e divisivel por 6. Manter os blocos inteiros e recortar
        // as duas bordas igualmente, sem mudar a abertura da camera.
        if (factor == 6) width = ((screen->w+47)/48)*8;
        else {
            if (screen->w % (16*factor)) return 0;
            width /= factor;
        }
    }
    const int trim = (width*factor-screen->w)/2;
    if (s.pixelScale != factor || s.trimX != trim) s.valid = 0;
    s.pixelScale = factor;
    s.trimX = trim;
#endif
    const int height = screen->h / factor;
    if (s.w != width || s.h != height) s.valid = 0;
    s.w = width; s.h = height; s.screen = screen;
    // Fundo: a distancia focal vale para a largura cheia. Livre: para o alvo.
    s.zoom = s.focal * (s.view ? float(s.room->w) : float(screen->w)/factor);
    s.bias = s.view != nullptr;
    tones(s);
#ifdef C3D_TEXTURE_TRIS
    const float fade = float(s.fade) * (255.0f/256);
    s.fogScale = s.fogFar > 0 ? 256.0f/s.fogFar : 0;
    s.haze[0] = int(root(s.fog.x)*fade);
    s.haze[1] = int(root(s.fog.y)*fade);
    s.haze[2] = int(root(s.fog.z)*fade);
#endif
    const float dt = float(clamp(int(ms), 0, 200)) * 0.001f;
    animate(s, dt);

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
#ifdef C3D_CUSTOM_POSE
        if (!C3D_CUSTOM_POSE(s, i))
#endif
            pose(s, i);
#ifdef C3D_SHADERS
        if (s.object[i].shader.id) prepareShader(s,i,dt);
#endif
        if (!s.slotVisible(i)) continue;
        const float z = toView(s, s.joint[i][0].o).z;
#ifdef C3D_LOD
        // Escolher uma vez para os dois nucleos, antes da camera espelhada.
        Object& o = s.object[i];
        if (o.lodMesh >= 0) {
            const float limit = z * (o.lodBelow + (o.reduced ? o.lodMargin : 0));
            o.reduced = z > kNear && s.zoom*o.worldScale < limit;
        }
#endif
        int k = s.shownCount++;
        for (; k && depth[k-1] > z; --k) { depth[k] = depth[k-1]; s.order[k] = s.order[k-1]; }
        depth[k] = z;
        s.order[k] = uint8_t(i);
    }
    const uint32_t posed = cycles();
#ifdef C3D_REFLECTIONS
    reflectScene(s,forks ? io : nullptr);
#endif
#ifdef C3D_STATIC_LAYER
    prepareLayer(s, forks ? io : nullptr);
#endif
    buildGeometry(s,forks ? io : nullptr);
    s.visible = s.batch[0].visible + s.batch[1].visible;
    s.dropped = s.batch[0].dropped + s.batch[1].dropped;
    s.tiles = 0;

    if (swapped) s.slot ^= 1;
    uint64_t* shown = s.shown[s.slot];
    const uint64_t all = ~0ull >> (63 - (s.w - 1) / tileWidth(s));
    for (int i = 0; i < strips; ++i) {
        const uint64_t now = s.batch[0].dirty[i] | s.batch[1].dirty[i];
        s.dirty[i] = full ? all : now | shown[i];
        // O alvo reduzido contem a pose anterior. O vidro contem a de duas trocas atras.
        if (scaled && swapped && !full) s.dirty[i] |= s.shown[s.slot ^ 1][i];
        shown[i] = now;
        s.tiles += __builtin_popcountll(s.dirty[i]);
    }
    bin(s);
    const uint32_t ready = cycles();
    Work* work = s.work;
    if constexpr (sizeof(s.work) <= 65536) {
        auto* ext = celer_video_ext(screen);
        if (ext && ext->work) {
            void* ram = ext->work(ext->base.ctx, sizeof(s.work));
            if (ram) work = static_cast<Work*>(ram);
        }
    }
    Half even{&s, 0, work}, odd{&s, 1, work+1};
    const bool dual = forks && io->forkFrame(io->ctx, paintHalf, &odd);
    paintHalf(&even);
    if (dual) io->joinFrame(io->ctx);
    else paintHalf(&odd);
    bool accelerated = false;
#ifdef C3D_SCALE_OFFSET
    if (scaled) {
        accelerated = scaleDirty(s,small,*video);
        if (!accelerated) s.valid = 0;
        // Se o driver recusou, ainda entregar um quadro inteiro sem reanimar.
        if (!accelerated) for (int y = 0; y < output->h; ++y) {
            auto* row = output->px + y*output->stride;
            const auto* src = small.px + (y/2)*small.stride;
            for (int x = 0; x < s.w; ++x) row[2*x] = row[2*x+1] = src[x];
        }
    }
#endif
#ifdef C3D_OVERLAY
    C3D_OVERLAY(s, *output);
#endif
    s.screen = nullptr;
    const uint32_t end = cycles();
    s.ticks[0] = posed - start; s.ticks[1] = ready - posed; s.ticks[2] = end - ready; s.ticks[3] = end - start;
    if (swapped || (screen->flags & CELER_SCREEN_VIDEO)) celer_video_rows(output, 0, accelerated ? 0 : uint32_t(output->h));
    return 1u | (dual ? 2u : 0u) | (swapped ? 4u : 0u) | (full ? 8u : 0u) |
           (work != s.work ? 16u : 0u) | (even.vector || odd.vector ? 32u : 0u) |
           (accelerated ? 64u : 0u);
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
