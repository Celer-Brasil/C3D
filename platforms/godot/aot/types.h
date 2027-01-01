// C++17 freestanding. No constructors with startup code or firmware allocator.
#if APP_DEFLATE
#include "deflate.h"
#else
#include "../../../core/lz4.inc"
#endif
struct Def {
    int kind, image;
    uint8_t centered, meshMotion;
    uint16_t autoplay;
    int bg, color;
    uint8_t align, valign, upper;
    int border, thickness;
    uint8_t toggle, oneShot, autostart, unique;
    int layer, mask;
    uint8_t monitor, monitorable;
    int font, cols, rows, first;
    uint8_t expand, animationPhysics;
    uint16_t ownerDepth;
    float hx, hy, radius;
};
struct Image {
    int x, y, w, h;
};
struct Pad {
    int x, y, w, h, offset, accent;
};
struct Glyph {
    int code, offset;
    short w, h, x, y, advance;
    uint16_t upper; // Face-relative index in what was padding.
};
struct Face {
    int first, count, height;
#if WITH_FONT_SPACING
    int glyphGap, spaceGap;
#endif
};
struct Style {
    int bg, border;
    short widths[4], radii[4];
    bool aa;
};
struct Widget {
    int face, style[3], ink[3], outline, stroke, dx, dy, shadow, pressed, disabled;
#if WITH_TEXTURE_PROGRESS
    int progress;
#endif
};
enum Type {
    NIL,
    BOOL,
    INT,
    REAL,
    STR,
    VEC,
    IVEC,
    OBJECT,
    ARRAY,
    DICT,
    RESOURCE,
    EVENT, MOUSE_MOTION, SCREEN_TOUCH, SCREEN_DRAG, ACTION_EVENT, CANVAS_TRANSFORM,
    CALLABLE,
    FUNCTION,
    TWEEN, TWEEN_STEP, TWEEN_SIGNAL,
    FILE_REF,
    JSON_REF,
    VEC3,
    TRANSFORM,
    BASIS,
    RECTANGLE,
    COLOR, GRADIENT, ENVIRONMENT, SKY_LAYER, SKY_MATERIAL, SOUND_STREAM,
    WORLD_3D, SPACE_RID, DIRECT_SPACE, BODY_RID, RAY_QUERY, BODY_STATE, ENUM_KEYS,
    ASTAR_3D, SHADER_MAT, SCENE_TREE
};
enum Op { Add, Sub, Mul, Div, Mod, Eq, Ne, Lt, Le, Gt, Ge, And, Or, In };
struct V {
    int t, i;
    float x, y;
#if WITH_SPACE
    float z;
#if WITH_BASIS
    float rx, ry, rz;
#endif
#endif
    float real() const {
        return t == REAL ? x : float(i);
    }
    int num() const {
        return t == REAL ? int(x) : i;
    }
    bool vector() const {
        return t == VEC || t == IVEC;
    }
};
struct Args {
    V a[5];
    int count;
    Args(std::initializer_list<V> list) : a{}, count(0) {
        for (auto v : list)
            a[count++] = v;
    }
};
#if WITH_SPACE
constexpr int MAX_NODES = SPATIAL_NODE_CAPACITY, MAX_LINKS = 256, MAX_DEPTH = 192;
#else
constexpr int MAX_NODES = 1200, MAX_LINKS = 1536, MAX_DEPTH = 1200;
#endif
#if WITH_SPARSE_FIELDS
#include "fields.h"
#endif
// AnimationPlayer keeps a string handle, never a vector or transform. Keep
// the type tag since a valid empty string (index zero) differs from nil.
struct ClipName {
    int t, i;
    operator V() const { return {t, i}; }
    ClipName &operator=(V v) {
        t = v.t;
        i = v.i;
        return *this;
    }
};
struct Node {
#if WITH_SPARSE_FIELDS
    Fields v;
#else
    V v[PROP_COUNT];
#endif
    ClipName animation;
    int def, script, parent, first, last, next, prev, gen;
    bool queued, inside;
#if WITH_PROCESS_MODES
    uint8_t processMode;
#endif
#if WITH_PROCESS_FLAGS
    uint8_t callbacks;
#endif
#if WITH_COMPOSITION
    bool packedRoot;
#endif
#if WITH_TOUCH_BUTTONS
    uint8_t touchHeld; // owner's Godot index + 1, zero while released
#endif
#if WITH_UNIQUE_NAMES
    uint16_t owner;
#endif
#if WITH_NINE_PATCH
    bool patchDirty;
#endif
    float at;
#if WITH_AREAS
    uint32_t overlaps;
#endif
};
struct Link {
    int from, event, to, method;
};
Node nodes[MAX_NODES + 1];
Link links[MAX_LINKS];
// Lambda conectada a um sinal: o V fica nesta raiz, que o coletor marca, e o
// Link guarda -(índice + 1) em .to.
constexpr int MAX_KEPT = 32;
V keptLambdas[MAX_KEPT];
int keptCount;
#if WITH_COMPOSITION
int viewportRoot;
#endif
bool treePaused;
#if WITH_SPACE && WITH_PHYSICS_MODES
bool bodyModesChanged;
#endif
int mouseMode;
int globals[GLOBAL_COUNT], linkCount, high, root, currentScene, nextScene, error, budget, generation;
#if WITH_TWEENS
struct TweenState {
    int serial, first, last, callbackGen;
    int trans, ease, pauseMode;
    V owner, callback;
};
struct TweenStep {
    int serial, next, prop, trans, ease;
    bool started;
    float duration, elapsed;
    V target, start, end;
};
constexpr int MAX_TWEENS = 16, MAX_TWEEN_STEPS = 32;
TweenState tweens[MAX_TWEENS+1];
TweenStep tweenSteps[MAX_TWEEN_STEPS+1];
int tweenSerial;
#endif
#if WITH_DEFERRED
// Positive keys dispatch methods. Negative keys assign properties.
struct DeferredCall { int id, gen, key; V value; };
constexpr int MAX_DEFERRED=32;
DeferredCall deferred[MAX_DEFERRED];
int deferredCount;
#endif
bool quit, changed;
CelerAppFrame *screen;
#ifdef C3D_SD_ASSETS
extern "C" const uint8_t *c3dReadAsset(const C3DAsset &a) {
    if (!screen || screen->bytes < sizeof(CelerAppFrameAssets)) return nullptr;
    auto *api = reinterpret_cast<CelerAppFrameAssets *>(screen);
    if (api->assetAbi != CELER_APP_ASSETS_V1 || !api->loadAsset) return nullptr;
    return api->loadAsset(api->assetCtx, a.offset, a.bytes, a.crc);
}
#include "sd_unpack.h"
#endif
uint32_t seed;
void fail(int code) {
    if (!error)
        error = code;
}
constexpr V integer(int v) {
    return {INT, v};
}
constexpr V boolean(bool v) {
    return {BOOL, v};
}
constexpr V number(float v) {
    return {REAL, 0, v};
}
// Canvas colors in ABGR32. Multiplication happens before RGB565 blending.
constexpr V rgba8(uint32_t packed) {
    return {COLOR, int(packed)};
}
constexpr uint32_t colorByte(float v) {
    return v > 0 ? (v < 1 ? uint32_t(v * 255 + .5f) : 255) : 0;
}
constexpr V rgba(float r = 0, float g = 0, float b = 0, float a = 1) {
    return rgba8(colorByte(r) | colorByte(g) << 8 | colorByte(b) << 16 | colorByte(a) << 24);
}
V mixColor(V from, V to, float t) {
    uint32_t c = 0;
    for (int i = 0; i < 32; i += 8) {
        float start = (uint32_t(from.i) >> i) & 255;
        float end = (uint32_t(to.i) >> i) & 255;
        c |= uint32_t(start + (end - start) * t + .5f) << i;
    }
    return rgba8(c);
}
V channel(V c, int shift) {
    return number(((uint32_t(c.i) >> shift) & 255) / 255.f);
}
void setChannel(V &c, int shift, V value) {
    c.i = int((uint32_t(c.i) & ~(255u << shift)) | (colorByte(value.real()) << shift));
}
V resource(int i) {
    return {RESOURCE, i};
}
constexpr V vec(float x = 0, float y = 0, int t = VEC) {
    return {t, 0, t == IVEC ? float(int(x)) : x, t == IVEC ? float(int(y)) : y};
}
#if WITH_SPACE
constexpr V vec3(float x = 0, float y = 0, float z = 0) {
    return {VEC3, 0, x, y, z};
}
#endif
bool shared(V v) {
    return v.t == OBJECT || v.t == ARRAY || v.t == DICT;
}
V node(int id) {
    return id ? V{OBJECT, id, float(nodes[id].gen)} : V{};
}
bool validNode(const V &v) {
    return v.t == OBJECT && v.i > 0 && v.i <= high && nodes[v.i].def && nodes[v.i].gen == v.x;
}
int idOf(const V &v) {
    if (!validNode(v)) {
        fail(2);
        return 0;
    }
    return v.i;
}
int lo(int a, int b) {
    return a < b ? a : b;
}
int hi(int a, int b) {
    return a > b ? a : b;
}
int clamp(int x, int a, int b) {
    return hi(a, lo(x, b));
}
int roundToInt(float x) {
    return int(x < 0 ? x - .5f : x + .5f);
}
bool same(const char *a, const char *b) {
    while (*a && *a == *b) {
        ++a;
        ++b;
    }
    return *a == *b;
}
bool truth(const V &v) {
#if WITH_SPACE
    if (v.t == VEC3)
        return v.x != 0 || v.y != 0 || v.z != 0;
#endif
    return v.t == REAL ? v.x != 0 : v.vector() ? v.x != 0 || v.y != 0 : v.i != 0;
}
bool equal(const V &a, const V &b) {
#if WITH_SPACE
#if WITH_BASIS
    if (a.t == TRANSFORM || b.t == TRANSFORM)
        return a.t == b.t && a.x == b.x && a.y == b.y && a.z == b.z && a.rx == b.rx && a.ry == b.ry &&
               a.rz == b.rz;
#endif
    if (a.t == VEC3 || b.t == VEC3 || a.t == BASIS || b.t == BASIS)
        return a.t == b.t && a.x == b.x && a.y == b.y && a.z == b.z;
#endif
    if (a.vector() && b.vector())
        return a.x == b.x && a.y == b.y;
    if (a.t == REAL || b.t == REAL)
        return a.real() == b.real();
    return a.t == b.t && a.i == b.i && a.x == b.x;
}
// Time-independent arena for compiled activation records. Recursive functions
// get explicit continuations from the emitter instead of recursing on the MCU stack.
// invoke() permits at most 16 nested calls. Explicit recursion and
// suspended frames have their own storage.
constexpr int SLOT_COUNT = MAX_CALL_WIDTH * 16 < 2048 ? MAX_CALL_WIDTH * 16 : 2048;
V slots[SLOT_COUNT];
int sp, callDepth;
V *reserve(int n) {
    if (n > SLOT_COUNT - sp) {
        fail(3);
        return nullptr;
    }
    V *f = slots + sp;
    sp += n;
    for (int i = 0; i < n; i++)
        f[i] = {};
    return f;
}
void release(int n) {
    sp -= n;
}
V dispatch(int, int, const V *, int);
int setter(int, int);
int getter(int, int);
int propertyKey(int);
int instantiate(int);
int sceneId(const char *);
int icon(const char *, int);
void animate(int, const char *, float, float previous = 0);
float strength(const char *);
void boot();
#if WITH_LAYOUT
bool needsSort;
V minimumSize(int id);
#if WITH_FLOW
int labelLines(int id);
#endif
#endif
#if WITH_FRAMES
#include "frames.h"
#endif
#if WITH_SPACE
#ifdef APP_WIDE_MESHES
using MeshMask = uint64_t;
inline int ctzMask(MeshMask m) { return __builtin_ctzll(m); }
#else
using MeshMask = unsigned;
inline int ctzMask(MeshMask m) { return __builtin_ctz(m); }
#endif
struct Triple {
    float x, y, z;
    operator V() const {
        return vec3(x, y, z);
    }
};
struct Collider {
    int def;
    uint16_t kind, meshMode;
    int index, offset, points;
    Triple pos, rot, half;
};
static_assert(sizeof(Collider) == 56, "Collider must match the packed scene");
struct BodyDef {
    int def, kind, first, count;
    MeshMask meshes;
    float mass, friction, bounce, gravityScale, linear, angular;
    Triple gravity;
    int ccd, locked, canSleep, monitor, maxContacts, massFlags;
    Triple center, inertia;
#if WITH_POOL
    int meshShift;
#endif
};
struct SpatialMeta {
    MeshMask meshes;
    int camera, exclude, flags;
#if WITH_CAST
    int shape;
    Triple half;
    float margin;
#endif
#if WITH_POOL
    bool pooled;
#endif
};
#endif
