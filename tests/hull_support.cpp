// Exercise the RV32F support search on the host, including its scalar tail.
#include "../platforms/godot/dynamics/hull_support.h"
#include <cassert>
#include <cmath>
#include <random>

#ifdef C3D_HULL_INDEX
template<size_t N, size_t M>
static void verifyIndex(const int32_t (&stream)[N], const uint16_t (&table)[M]) {
    constexpr int count = N / 3;
    assert(table[0] == count && table[1] == 99 && table[97] == M);
    btVector3 vertices[count];
    for (int i = 0; i < count; ++i)
        vertices[i].setValue(stream[3*i] / 65536.f, stream[3*i+1] / 65536.f, stream[3*i+2] / 65536.f);
    for (const auto &v : vertices)
        for (int i = 0; i < 3; ++i)
            assert(std::abs(v[i]) <= table[98]);
    for (int i = 1; i <= 96; ++i) {
        assert(table[i] < table[i+1] && table[i+1] <= M);
        for (int j = table[i]; j < table[i+1]; ++j)
            assert(table[j] < count && (j == table[i] || table[j-1] < table[j]));
    }
    auto check = [&](btVector3 dir) {
        float ref, result;
        int expected = c3dHullMaxDot(dir, vertices, count, ref);
        int actual = c3dHullMaxDot(dir, vertices, count, result, table);
        assert(expected == actual && ref == result);
    };
    std::mt19937 rng(N);
    std::uniform_real_distribution<float> unit(-1, 1);
    for (int k = 0; k < 20000; ++k) {
        float scale = std::ldexp(1.f, int(rng() % 209) - 104);
        check({unit(rng)*scale, unit(rng)*scale, unit(rng)*scale});
    }
    // Every face boundary and both adjacent representable directions.
    for (int axis = 0; axis < 3; ++axis)
        for (float sign : {-1.f, 1.f})
            for (float u : {-1.f, -.5f, 0.f, .5f, 1.f})
                for (float v : {-1.f, -.5f, 0.f, .5f, 1.f})
                    for (float toward : {-2.f, 0.f, 2.f}) {
                        btVector3 d(0,0,0);
                        d[axis] = sign;
                        d[(axis+1)%3] = std::nextafter(u, toward);
                        d[(axis+2)%3] = v;
                        check(d);
                    }
    check({0.f, -0.f, 0.f});
    check({0x1p-80f, 0.f, 0.f});
    check({0.f, 0x1p96f, 0.f});
}
#endif

int main() {
#ifdef C3D_HULL_INDEX
#include "hulls.inc"
#endif
    std::mt19937 engine(59);
    std::uniform_real_distribution<float> coord(-30, 30);
    auto vector = [&] { return btVector3(coord(engine), coord(engine), coord(engine)); };
    for (int sample = 0; sample < 256; ++sample) {
        const auto dir = sample ? vector() : btVector3(0, 0, 0);
        btVector3 points[129];
        int winner = -1;
        float best = -SIMD_INFINITY;
        for (int n = 0; n <= 129; ++n) {
            if (n) {
                int i = n - 1;
                points[i] = i && i % 5 == 0 ? points[winner] : vector();
                const auto &p = points[i];
                // Scalar FP32 evaluation order in the S31 Bullet build.
                float xy = std::fma(p.x(), dir.x(), p.y() * dir.y());
                float value = std::fma(p.z(), dir.z(), xy);
                if (value > best) {
                    best = value;
                    winner = i;
                }
            }
            float value;
            assert(c3dHullMaxDot(dir, points, n, value) == winner);
            assert(value == best);
        }
    }
}
