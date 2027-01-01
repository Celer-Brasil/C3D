#define C3D_APP1
// Private raster arena, independent of the Bullet allocator and scene tree.
#include <stdint.h>
#include "model.inc"
#ifdef C3D_CUBEMAP
static uint16_t envPixels[environmentMapsBytes/2];
#endif
#ifdef C3D_OVERLAY_DEPTH
// The core normally discards depth when the strip worker is reused.
static uint16_t overlayZ[(600/rasterScale)*(((1024+8*rasterScale-1)/(8*rasterScale))*8)];
#endif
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

#ifndef C3D_FLORA_RAM
#define C3D_FLORA_RAM 0u
#endif
#ifdef C3D_APP_ARENA
static_assert(alignof(c3d::State) <= 64);
extern "C" {
struct RasterArena { uint32_t magic, bytes; uint8_t* base; };
static_assert(sizeof(RasterArena) == 12);
__attribute__((used, externally_visible))
volatile RasterArena c3d_raster_arena = {0x314d4152, (c3d::kArena + modelBytes + C3D_FLORA_RAM + 255u) & ~255u, nullptr};
}
#define arena (c3d_raster_arena.base)
#else
alignas(c3d::State) static uint8_t arena[c3d::kArena + modelBytes + C3D_FLORA_RAM];
#endif
static bool haveBackground;
#ifdef C3D_ATMOSPHERE
static const c3d::Atmosphere::Profile c3dAtmosphereProfiles[] = {
#ifdef C3D_ATMOSPHERE_PROFILES
    C3D_ATMOSPHERE_PROFILES,
#endif
    {}
};
#endif
#ifdef C3D_DECALS
extern "C" bool rasterDecal(int i, const float* pose, const uint32_t* pixels, const uint8_t* fade, unsigned mask) {
    auto& s = c3d::state(arena);
    if (pose) {
        if (i >= C3D_DECALS) return false;
        auto& d = s.decals[i];
        auto vec = [&](int j) -> c3d::Vec { return {-pose[j+2], -pose[j], pose[j+1]}; };
        auto same = [](c3d::Vec a, c3d::Vec b) { return a.x == b.x && a.y == b.y && a.z == b.z; };
        if (i < s.decalCount && d.pixels == pixels && d.fade == fade && d.mask == mask &&
            same(d.origin,vec(0)) && same(d.axis[0],vec(3)) && same(d.axis[1],vec(6)) &&
            same(d.axis[2],vec(9))) return true;
        d.pixels = pixels;
        d.fade = fade;
        d.mask = mask;
        d.origin = vec(0);
        for (int k=0; k<3; ++k) d.axis[k] = vec(3+3*k);
    } else {
        if (i == s.decalCount) return true;
        s.decalCount = i;
    }
    s.valid = 0;
#ifdef C3D_RETAIN_STRIPS
    s.damage.full = true;
#endif
    return true;
}
#endif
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
extern "C" float overlayDistance(float x, float y, float z) {
    const auto &s = c3d::state(arena);
    auto v = c3d::Vec{-z,-x,y} - s.eye;
    return __builtin_sqrtf(c3d::dot(v,v));
}
extern "C" float overlaySurface(int x, int y) {
#ifdef C3D_OVERLAY_DEPTH
    auto &s = c3d::state(arena);
    int col = (x + s.trimX)/rasterScale, row = y/rasterScale;
    if (col >= 0 && row >= 0 && col < s.w && row < s.h) {
        unsigned z = overlayZ[row*s.w+col];
        if (z) return c3d::kDepth/z;
    }
#endif
    return 1.e20f;
}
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
static int poseKeys[c3d::kObjects][5];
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
#ifdef C3D_DECALS
    auto& s = c3d::state(arena);
    s.decalCount = 0;
    static_assert(sizeof(decalLayers) <= sizeof(s.layers));
    __builtin_memcpy(s.layers, decalLayers, sizeof(decalLayers));
#endif
#ifdef C3D_CUBEMAP
    if (!unpackBlock(environmentMaps, sizeof environmentMaps, reinterpret_cast<uint8_t*>(envPixels),
                     environmentMapsBytes)) return false;
#endif
    return unpackBlock(model, sizeof model, arena + c3d::kArena, modelBytes) &&
#ifdef C3D_DELTA_MODEL
           restoreModel(arena + c3d::kArena) &&
#endif
           core_set(arena, SetPack, c3d::kArena) && core_step(arena, -1, 0);
}
#ifdef C3D_PROCEDURAL_SKY
extern "C" void rasterSky(const uint32_t* colors, float gain, uint32_t fog, float density) {
    auto& s = c3d::state(arena);
    float far = density > 0 ? 1.f/density : 0.f;
    if (s.skyRamp == colors && s.fogRGB == fog && s.fogFar == far && s.skyGain == gain) return;
    s.skyRamp = colors;
    s.skyGain = gain;
    s.fogRGB = fog;
    s.fogFar = far;
    core_set(arena,SetFog,int(__builtin_bswap32(fog)>>8));
    s.valid = 0;
#ifdef C3D_RETAIN_STRIPS
    s.damage.full = true;
#endif
}
#endif
#ifdef C3D_SCENE_LIGHTS
#if defined(C3D_LIVE_OMNI) || defined(C3D_LIVE_SUN)
static bool lampMoved;
#endif
#ifdef C3D_LIVE_SUN
extern "C" void rasterSun(int slot, float x, float y, float z, unsigned color) {
    auto& lamp = c3d::sceneLights[slot];
    auto linear = [](unsigned a) { float f = (a&255)/255.f; return f*f; };
    c3d::Vec rgb{linear(color),linear(color>>8),linear(color>>16)};
    if (lamp.axis.x == x && lamp.axis.y == y && lamp.axis.z == z &&
        lamp.energy.x == rgb.x && lamp.energy.y == rgb.y && lamp.energy.z == rgb.z) return;
    lamp.axis = {x,y,z};
    lamp.energy = rgb;
    lampMoved = true;
}
#endif
#ifdef C3D_LIVE_OMNI
extern "C" void rasterSpot(int slot, float x, float y, float z, float dx, float dy, float dz) {
    auto &lamp = c3d::sceneLights[slot];
    if (lamp.pos.x == x && lamp.pos.y == y && lamp.pos.z == z &&
        lamp.axis.x == dx && lamp.axis.y == dy && lamp.axis.z == dz) return;
    lamp.pos = {x,y,z};
    lamp.axis = {dx,dy,dz};
    lampMoved = true;
}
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
#if defined(C3D_LIVE_OMNI) || defined(C3D_LIVE_SUN)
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
#if defined(C3D_TERRAIN_WORDS) || defined(C3D_WIDE_TERRAIN)
#ifdef C3D_TERRAIN_WORDS
extern "C" void rasterTerrainWords(const unsigned *words) {
    bool changed = false;
    for (unsigned i=1; i<C3D_TERRAIN_WORDS; ++i) {
        changed |= terrainVisible[i] != words[i-1];
        terrainVisible[i] = words[i-1];
    }
    if (!changed) return;
#else
extern "C" void rasterHighTerrain(unsigned mask) {
    uint64_t value = uint32_t(terrainVisible) | (uint64_t(mask) << 32);
    if (terrainVisible == value) return;
    terrainVisible = value;
#endif
    auto& s = c3d::state(arena);
    s.valid = 0;
#ifdef C3D_RETAIN_STRIPS
    s.damage.full = true;
#endif
}
#endif
// A look-at point alone loses roll, and has no horizontal axis when the
// camera points straight down. Keep the two orthogonal axes from Camera3D.
extern "C" void rasterCamera(const float *pose) {
    auto &s = c3d::state(arena);
    const c3d::Vec eye{pose[0],pose[1],pose[2]}, fwd{pose[3],pose[4],pose[5]},
                   right{pose[6],pose[7],pose[8]};
    if (!__builtin_memcmp(&s.eye, &eye, sizeof eye) &&
        !__builtin_memcmp(&s.fwd, &fwd, sizeof fwd) &&
        !__builtin_memcmp(&s.right, &right, sizeof right)) return;
    s.eye = eye;
    s.fwd = fwd;
    s.target = eye + fwd;
    s.right = right;
    s.up = c3d::cross(right, fwd);
#ifdef C3D_STATIC_GEOMETRY
    s.projected = false;
#endif
#ifdef C3D_RETAIN_STRIPS
    s.damage.full = true;
#endif
}
extern "C" bool rasterSet(int k, int v) {
#ifdef C3D_GRID_FIRST
    // The tree uses one visibility bit for the whole grid. Region meshes
    // occupy the tail of the raster slots, including the high 32 bits.
    if (k == SetVisibleMask) {
        auto &s = c3d::state(arena);
        constexpr c3d::ObjectMask bit = c3d::ObjectMask(1) << C3D_GRID_FIRST;
        auto mask = c3d::ObjectMask(uint32_t(v));
#ifdef C3D_TERRAIN
#if defined(C3D_TERRAIN_WORDS)
        terrainVisible[0] = uint32_t(v);
#elif defined(C3D_WIDE_TERRAIN)
        terrainVisible = (terrainVisible & ~uint64_t(0xffffffffu)) | uint32_t(v);
#else
        terrainVisible = uint32_t(v);
#endif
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
    if (k == SetVisibleMask) {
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
#if defined(C3D_TERRAIN) && defined(C3D_GRID_FIRST)
#if defined(C3D_TEST) || defined(C3D_TIRE_DIAGNOSTIC)
#define C3D_TEST_ROAD
extern "C" float rasterTerrainDelta(float, float, float);
#endif
#if defined(C3D_TEST_ROAD) || defined(C3D_WHEEL_FIT)
#define C3D_ROAD_QUERY
#endif
#endif
#if defined(C3D_TEST_ROAD) || defined(C3D_WHEEL_FIT)
// Use the packed vertices and current joint matrices from
// the draw pass. The sign is negative below the tangent plane at the ray hit.
extern "C" float rasterMeshClearance(int slot, const float *point, const float *normal, float *road) {
    auto &s = c3d::state(arena);
    if (!s.pack || unsigned(slot) >= c3d::kObjects || unsigned(s.object[slot].mesh) >= s.pack->meshes)
        return 1e6f;
    if (!road) c3d::pose(s,slot);
    const auto *base = reinterpret_cast<const uint8_t *>(s.pack);
    const auto &m = s.pack->mesh[s.object[slot].mesh];
    const auto *v = reinterpret_cast<const c3d::Vertex *>(base + m.vertAt);
    c3d::Vec n{-normal[2], -normal[0], normal[1]}, origin{-point[2], -point[0], point[1]};
    float lowest = 1e6f;
    for (unsigned i=0; i<m.verts; ++i) {
        const auto &p = v[i];
        c3d::Vec local{p.x/2048.f, p.y/2048.f, p.z/2048.f};
        auto world = c3d::place(s.joint[slot][p.bone], local);
        float distance = c3d::dot(world-origin,n);
        if (distance < lowest) lowest = distance;
#ifdef C3D_TEST_ROAD
        if (!road) continue;
        // Compare each tread vertex with the packed triangles directly below
        // or above it. At a ramp edge the tangent plane can miss the next face.
        float delta = rasterTerrainDelta(-world.y, world.z, -world.x);
        if (delta != 1e6f && -delta < *road) *road = -delta;
#endif
    }
    return lowest;
}
#endif
#ifdef C3D_ROAD_QUERY
// Compare physics contacts (Godot axes) against the actual packed terrain,
// including quantization, sector origins, scale and runtime selection.
static float roadHeight(float x, float y, float z, c3d::Vec *slope) {
    const auto &s = c3d::state(arena);
    const auto *base = arena + c3d::kArena;
    const auto *pack = reinterpret_cast<const c3d::Pack *>(base);
    float closest = 1e6f;
    for (int k = C3D_GRID_FIRST; k < c3d::kObjects; ++k) {
        const auto &o = s.object[k];
        if (unsigned(o.mesh) >= pack->meshes) continue;
        const auto &m = pack->mesh[o.mesh];
        const auto *v = reinterpret_cast<const c3d::Vertex *>(base + m.vertAt);
        const auto *faces = reinterpret_cast<const c3d::Face *>(base + m.faceAt);
        float scale = o.scale / 2048.f;
        const float radius = m.radius*o.scale;
        if (scale <= 0 || c3d::size(z+o.pos.x)>radius || c3d::size(x+o.pos.y)>radius) continue;
        float px = (-z - o.pos.x) / scale, py = (-x - o.pos.y) / scale;
        for (unsigned i = 0; i < m.faces; ++i) {
            const auto &f = faces[i];
            const auto &a = v[f.a], &b = v[f.b], &c = v[f.c];
            if ((px<a.x && px<b.x && px<c.x) || (px>a.x && px>b.x && px>c.x) ||
                (py<a.y && py<b.y && py<c.y) || (py>a.y && py>b.y && py>c.y)) continue;
            float dx = px-a.x, dy = py-a.y, bx = b.x-a.x, by = b.y-a.y;
            float cx = c.x-a.x, cy = c.y-a.y, det = bx*cy-by*cx;
            if (!det) continue;
            float u = (dx*cy-dy*cx)/det, w = (dy*bx-dx*by)/det;
            if (u < 0 || w < 0 || u+w > 1) continue;
            float d = o.pos.z + scale*(a.z + u*(b.z-a.z) + w*(c.z-a.z)) - y;
            if (c3d::size(d) >= c3d::size(closest)) continue;
            closest = d;
            if (slope) {
                float bz=b.z-a.z, cz=c.z-a.z;
                *slope={(by*cz-bz*cy)/det,(bz*cx-bx*cz)/det,1};
            }
        }
    }
    return closest;
}
#ifdef C3D_TEST_ROAD
extern "C" float rasterTerrainDelta(float x, float y, float z) {
    return roadHeight(x,y,z,nullptr);
}
#endif
#endif
#ifdef C3D_WHEEL_FIT
extern "C" float rasterTreadLift(unsigned mask, const float* point, const float* normal,
                                  const float* axis, float shift, float radius) {
#ifdef C3D_ROAD_QUERY
    // The contact ray sees one triangle. Near a crest or seam the tread
    // can land on another one. Test the lower band after the tangent lift.
    auto &s=c3d::state(arena);
    if (!s.pack) return shift;
    c3d::Vec up{axis[2],axis[0],-axis[1]}, n{-normal[2],-normal[0],normal[1]};
    c3d::Vec origin{-point[2],-point[0],point[1]};
    if (up.z<.5f || n.z<.5f) return shift;
    const float band=c3d::lower(.05f,.2f*radius);
    float extra=0;
    for (; mask; mask&=mask-1) {
        int slot=__builtin_ctz(mask);
        if (unsigned(s.object[slot].mesh)>=s.pack->meshes) continue;
        const auto& mesh=s.pack->mesh[s.object[slot].mesh];
        auto *vertices=reinterpret_cast<const c3d::Vertex*>(arena+c3d::kArena+mesh.vertAt);
        for (unsigned i=0; i<mesh.verts; ++i) {
            const auto& v=vertices[i];
            auto p=c3d::place(s.joint[slot][v.bone],{v.x/2048.f,v.y/2048.f,v.z/2048.f})+up*shift;
            if (c3d::dot(p-origin,n)>band) continue;
            c3d::Vec slope{};
            float delta=roadHeight(-p.y,p.z,-p.x,&slope);
            if (delta<=.0005f || delta>band) continue;
            // Reject walls and unrelated surfaces that cross the suspension.
            float incidence=c3d::dot(up,slope);
            if (incidence<.5f || c3d::dot(slope,slope)>4.f) continue;
            extra=c3d::upper(extra,delta/incidence);
        }
    }
    shift+=extra;
#endif
    return shift;
}
#endif
#ifdef C3D_TEST
extern "C" void rasterCameraPose(float *out) {
    const auto &s = c3d::state(arena);
    const c3d::Vec view[] = {s.eye, s.target, s.right, s.up};
    for (auto v : view) {
        *out++ = v.x;
        *out++ = v.y;
        *out++ = v.z;
    }
}
#endif
#if defined(C3D_TEST) && defined(C3D_CUBE_SKY) && defined(C3D_PROBES)
extern "C" int rasterProbes(bool enable, uint16_t *faces) {
    c3d::ignoreProbes = !enable;
    c3d::state(arena).valid = 0;
    for (int i=0; i<6; ++i) {
        float k=i%2 ? -1.f : 1.f;
        faces[i]=c3d::cubeSky({i/2==0 ? k : 0, i/2==1 ? k : 0, i/2==2 ? k : 0});
    }
    return sizeof(c3d::probes)/sizeof(*c3d::probes);
}
#endif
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

#ifdef C3D_BILLBOARD_LAYER
extern "C" void drawBillboards(uint16_t *pixels);
#endif
#ifdef C3D_TRAIL_LAYER
extern "C" void drawWorldTrails(uint16_t *pixels);
#endif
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
#ifdef C3D_TRAIL_LAYER
    // Draw the world-space smoke before upscaling, never on top of the HUD.
    drawWorldTrails(now[0]);
#endif
#ifdef C3D_BILLBOARD_LAYER
    drawBillboards(now[0]);
#endif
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
#ifdef C3D_WIDE_BODIES
extern "C" void rasterVisibleMask64(uint64_t mask) {
    auto &s = c3d::state(arena);
    if (s.visibleMask == mask) return;
#ifdef C3D_RETAIN_STRIPS
    s.damage.moved |= s.visibleMask ^ mask;
#endif
    s.visibleMask = mask;
    s.valid = 0;
}
#endif
#ifdef C3D_OCEAN
extern "C" void rasterOcean(bool active, float time, float storm) {
    auto &s = c3d::state(arena);
    if (s.ocean.active != active) {
        s.ocean.active = active;
        s.valid = 0;
    }
    s.ocean.time = time;
    s.ocean.storm = storm;
}
#endif
#ifdef C3D_SWAY
extern "C" void rasterSway(uint64_t mask) {
    auto &s = c3d::state(arena);
    auto m = static_cast<c3d::ObjectMask>(mask);
    if (s.sway.mask != m) {
        s.sway.mask = m;
        s.sway.follow = -1;
        s.sway.ready = false;
        s.valid = 0;
    }
}
#endif
#ifdef C3D_STATIC_LAYER
extern "C" void rasterStaticLayer(uint64_t mask) {
    auto &s = c3d::state(arena);
    auto m = static_cast<c3d::ObjectMask>(mask);
    if (s.layerMask != m) {
        s.layerMask = m;
        s.layerReady = false;
        s.valid = 0;
    }
}
#endif
#ifdef C3D_ATMOSPHERE
extern "C" void rasterAtmosphere(bool active, float clock, float rain, float strike, float warning,
                                 float tx, float ty, float tz, int lampSlot, float ground, bool flat,
                                 int profileStart, int profileCount, int rainAmount, float rainSpeed,
                                 float rainSlope, uint16_t rainColor) {
    auto &s = c3d::state(arena);
    auto &w = s.weather;
    if (w.active != active || w.flat != flat || w.ground != ground || w.lamp != lampSlot) {
        w.active = active;
        w.flat = flat;
        w.ground = ground;
        w.lamp = lampSlot;
        w.aimed = active;
        s.valid = 0;
    }
    if (!active) return;
    w.clock = clock;
    w.rain = rain;
    w.strike = strike;
    w.warning = warning;
    w.target = {-tz, -tx, ty};
    w.amount = rainAmount;
    w.speed = rainSpeed;
    w.slope = rainSlope;
    w.color = rainColor;
    w.profiles = profileCount > 0 ? c3dAtmosphereProfiles + profileStart : nullptr;
    w.layers = profileCount;
}
#endif
extern "C" bool rasterTouched(int x0, int y0, int x1, int y1) {
    const auto &s = c3d::state(arena);
    if (s.w <= 0 || s.h <= 0) return true;
    const int scale = rasterScale;
    const int tile = c3d::tileWidth(s);
    int lx = x0 / scale, rx = (x1 + scale - 1) / scale;
    int ty = y0 / scale, by = (y1 + scale - 1) / scale;
    if (lx < 0) lx = 0;
    if (rx > s.w) rx = s.w;
    if (ty < 0) ty = 0;
    if (by > s.h) by = s.h;
    if (lx >= rx || ty >= by) return false;
    const int t0 = lx / tile, t1 = (rx - 1) / tile;
    const uint64_t cols = (~0ull << t0) & (~0ull >> (63 - t1));
    const int s0 = ty / c3d::kStrip, s1 = (by - 1) / c3d::kStrip;
    for (int row = s0; row <= s1; ++row)
        if (s.paintedMask[row] & cols) return true;
    return false;
}

static uint32_t drawFrame(uint16_t *pixels, int stride, int dt, int *rect, CelerVideoExt *vext, uint32_t directFlags) {
    const bool direct = (directFlags & CELER_APP_VIDEO_DIRECT) != 0;
    if constexpr (rasterScale == 4 || rasterScale == 8) {
#ifdef C3D_TEST
        if (!forceFullRaster)
#endif
        {
            if (direct) haveBackground = false;
            return retained<rasterScale>(pixels, stride, dt, rect);
        }
    }
    auto &s = c3d::state(arena);
#ifdef C3D_RETAIN_STRIPS
    auto &d = s.damage;
    constexpr int rows = rasterScale * c3d::kStrip;
    static c3d::ObjectMask prevMoved;
    static int prevFirst = c3d::kStrips, prevEnd = 0;
    static bool prevFull;
    const bool curFull = d.full;
    const c3d::ObjectMask curMoved = d.moved;
    const int curFirst = rect[1] / rows;
    const int curEnd = (rect[3] + rows - 1) / rows;
    d.full |= !haveBackground;
    if (direct) {
        if (!(directFlags & CELER_APP_VIDEO_RETAINED) || s.valid < 2) d.full = true;
        d.full |= prevFull;
        d.moved |= prevMoved;
    }
#ifdef C3D_TEST
    d.full |= forceFullRaster;
#endif
    for (const auto &o : s.object)
        if (o.mesh >= 0 && (o.clip >= 0 || o.parent >= 0))
            d.full = true;
    // Restore the UI's entire damage before alpha compositing. The display
    // and painter must agree on the exact extent of the restored background.
    d.first = curFirst;
    d.end = curEnd;
    if (direct && prevFirst < prevEnd) {
        if (prevFirst < d.first) d.first = prevFirst;
        if (prevEnd > d.end) d.end = prevEnd;
    }
    if (!d.full && !d.moved && d.first >= d.end) {
        for (auto &t : s.ticks) t = 0;
        for (auto &m : s.paintedMask) m = 0;
        prevFull = curFull;
        prevMoved = curMoved;
        prevFirst = curFirst;
        prevEnd = curEnd;
        return 1;
    }
    const uint32_t sflags = (vext ? uint32_t(CELER_SCREEN_VIDEO) : 0u) | (direct
        ? (1u | CELER_SCREEN_SWAP | ((directFlags & CELER_APP_VIDEO_RETAINED) ? CELER_SCREEN_RETAINED : 0u))
        : 2u);
    CelerScreen screen{pixels, stride, 1024, 600, rasterScale, int32_t(sflags), nullptr, vext};
    uint32_t result = core_frame(arena, dt, &screen);
    rect[0] = 0;
    rect[1] = d.first * rows;
    rect[2] = 1024;
    rect[3] = d.end * rows;
    haveBackground = result && !s.dropped && !s.batch[0].fallback && !s.batch[1].fallback;
    prevFull = curFull || !haveBackground;
    prevMoved = curMoved;
    prevFirst = curFirst;
    prevEnd = curEnd;
    d = {};
    return result;
#else
    if (direct && rect[0] < rect[2] && rect[1] < rect[3] && s.w > 0 && s.h > 0) {
        // Restaurar o fundo 3D sob qualquer controle de HUD que mudou neste buffer.
        const int scale = rasterScale;
        const int tile = c3d::tileWidth(s);
        int lx = rect[0] / scale, rx = (rect[2] + scale - 1) / scale;
        int ty = rect[1] / scale, by = (rect[3] + scale - 1) / scale;
        if (lx < 0) lx = 0;
        if (rx > s.w) rx = s.w;
        if (ty < 0) ty = 0;
        if (by > s.h) by = s.h;
        if (lx < rx && ty < by) {
            const int t0 = lx / tile, t1 = (rx - 1) / tile;
            const uint64_t cols = (~0ull << t0) & (~0ull >> (63 - t1));
            const int s0 = ty / c3d::kStrip, s1 = (by - 1) / c3d::kStrip;
            uint64_t *nextShown = s.shown[s.slot ^ 1];
            for (int row = s0; row <= s1; ++row) nextShown[row] |= cols;
        }
    }
    const uint32_t sflags = (vext ? uint32_t(CELER_SCREEN_VIDEO) : 0u) | (direct
        ? (1u | CELER_SCREEN_SWAP | ((directFlags & CELER_APP_VIDEO_RETAINED) ? CELER_SCREEN_RETAINED : 0u))
        : 2u);
    CelerScreen screen{pixels, stride, 1024, 600, rasterScale, int32_t(sflags), nullptr, vext};
    uint32_t result = core_frame(arena, dt, &screen);
    if (direct) {
        int s0 = c3d::kStrips, s1 = -1;
        uint64_t cols = 0;
        const int strips = (s.h + c3d::kStrip - 1) / c3d::kStrip;
        for (int row = 0; row < strips; ++row) {
            if (!s.paintedMask[row]) continue;
            if (row < s0) s0 = row;
            s1 = row;
            cols |= s.paintedMask[row];
        }
        if (cols) {
            const int tile = c3d::tileWidth(s) * rasterScale;
            const int c0 = __builtin_ctzll(cols);
            int c1 = 63;
            while (c1 > c0 && !((cols >> c1) & 1ull)) --c1;
            rect[0] = c0 * tile;
            rect[1] = s0 * c3d::kStrip * rasterScale;
            rect[2] = (c1 + 1) * tile;
            rect[3] = (s1 + 1) * c3d::kStrip * rasterScale;
            if (rect[2] > 1024) rect[2] = 1024;
            if (rect[3] > 600) rect[3] = 600;
        } else {
            rect[0] = rect[1] = rect[2] = rect[3] = 0;
        }
    } else {
        rect[0] = rect[1] = 0;
        rect[2] = 1024;
        rect[3] = 600;
    }
    return result;
#endif
}

// Reuse the engine's geometry and strip workers. The IO prefix belongs to
// this private arena and borrows the optional APP1 callbacks for one tick.
extern "C" uint32_t rasterDraw(CelerAppFrame *frame, int *rect, uint32_t *ticks) {
#ifdef C3D_BIOME
    if (!core_step(arena, frame->deltaMs, 0)) return 0;
#elif defined(C3D_GRID_FIRST)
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
    CelerVideoExt vext{};
    CelerVideoExt *vextPtr = nullptr;
    uint32_t directFlags = 0;
#ifdef CELER_APP_VIDEO_V1
    if (frame->bytes >= sizeof(CelerAppFrameVideo)) {
        auto *video = reinterpret_cast<CelerAppFrameVideo *>(frame);
        if (video->videoAbi == CELER_APP_VIDEO_V1) {
            directFlags = video->videoFlags;
            if (video->videoWork) {
                vext.base.size = sizeof(CelerVideoExt);
                vext.base.ctx = video->videoCtx;
                vext.work = video->videoWork;
                vextPtr = &vext;
            }
        }
    }
#endif
    uint32_t result = drawFrame(frame->pixels, frame->stride, frame->deltaMs, rect, vextPtr, directFlags);
#ifdef CELER_APP_JOBS_V1
    *io = {};
#endif
    if (ticks) {
        const auto &s = c3d::state(arena);
        for (int i = 0; i < 3; ++i)
            ticks[i] = s.ticks[i];
#ifdef C3D_PROFILE_GEOMETRY
        ticks[3] = s.batch[0].submitted + s.batch[1].submitted;
        ticks[4] = s.visible;
        ticks[5] = s.dropped;
#endif
    }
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
