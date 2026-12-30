// C3D adaptation for Bullet 3.25. RV32F -Os otherwise calls btVector3::dot
// for each vertex, spilling the loop bounds and reloading the direction.
// Keep the original order of the two fused operations and of equal maxima.
#include "LinearMath/btVector3.h"

// APP1 only. Each immutable hull points at the support table baked from
// its own quantized stream. Other shapes and mutable worlds use the scan.
#ifdef C3D_HULL_INDEX
#include <stdint.h>
static inline int c3dHullBin(float v, float half) {
    return v < 0.f ? (v < -half ? 0 : 1) : (v < half ? 2 : 3);
}

static inline int c3dHullCell(float x, float y, float z) {
    float a = __builtin_fabsf(x), b = __builtin_fabsf(y), c = __builtin_fabsf(z);
    if (!(a <= 0x1p96f && b <= 0x1p96f && c <= 0x1p96f))
        return -1;
    int face = 0;
    float u = y, v = z, major = x;
    if (b > a && b >= c) {
        face = 2; major = y; u = z; v = x;
    } else if (c > a && c > b) {
        face = 4; major = z; u = x; v = y;
    }
    float magnitude = __builtin_fabsf(major);
    if (magnitude < 0x1p-80f)
        return -1;
    float half = .5f * magnitude;
    return (face + (major < 0.f)) * 16 + 4 * c3dHullBin(u, half) + c3dHullBin(v, half);
}
#endif


static __attribute__((noinline)) int c3dHullMaxDot(const btVector3 &dir, const btVector3 *points,
                                                   int count, btScalar &best, const void *data = nullptr) {
    const float x = dir.x(), y = dir.y(), z = dir.z();
    float value = -SIMD_INFINITY;
    int winner = -1;
    auto dot = [&](int i) __attribute__((always_inline)) {
        const auto &p = points[i];
        return __builtin_fmaf(p.z(), z, __builtin_fmaf(p.x(), x, p.y() * y));
    };
    auto consider = [&](int i, float v) __attribute__((always_inline)) {
        if (v > value) {
            value = v;
            winner = i;
        }
    };
#ifdef C3D_HULL_INDEX
    const auto *table = static_cast<const uint16_t *>(data);
    if (table && table[0] == count) {
        int cell = c3dHullCell(x, y, z);
        if (cell >= 0) {
            const uint16_t *end = table + table[2 + cell];
            for (auto *it = table + table[1 + cell]; it != end; ++it)
                consider(*it, dot(*it));
            best = value;
            return winner;
        }
    }
#endif
    int i = 0;
    for (; i + 3 < count; i += 4) {
        const float a = dot(i), b = dot(i+1), c = dot(i+2), d = dot(i+3);
        consider(i, a);
        consider(i+1, b);
        consider(i+2, c);
        consider(i+3, d);
    }
    for (; i < count; ++i)
        consider(i, dot(i));
    best = value;
    return winner;
}
