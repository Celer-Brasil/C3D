// Scalar and Vector2 math for the 2D APP1 profile. The S31 blob links no
// libm (build_core.py uses -nostdlib), so the routines beyond the float
// builtins live here. Included from runtime.h under WITH_MATH, inside
// namespace app, after vectorRoot().
#if !WITH_SPACE
constexpr float MATH_PI = 3.14159265358979323846f;
V mathNaN() { return number(__builtin_nanf("")); }
// Converting a float outside ±2^23 to int is undefined, and every float of
// that magnitude is already integral, so return it unchanged.
inline float mathFloor(float x) {
    if (!(x > -8388608.f && x < 8388608.f))
        return x;
    float n = float(int(x));
    return n - float(n > x);
}
inline float mathCeil(float x) {
    if (!(x > -8388608.f && x < 8388608.f))
        return x;
    float n = float(int(x));
    return n + float(n < x);
}
// Halfway cases go away from zero, like roundf() and Godot 4.
inline float mathRound(float x) {
    if (!(x > -8388608.f && x < 8388608.f))
        return x;
    float n = float(int(x));
    return x < 0 ? n - float(x - n <= -.5f) : n + float(x - n >= .5f);
}
// Exact remainder by subtraction: each step removes a power of two times
// the divisor no larger than r, which is an exact float subtraction.
inline float mathFmod(float a, float b) {
    float r = __builtin_fabsf(a), divisor = __builtin_fabsf(b);
    if (!divisor || !__builtin_isfinite(r))
        return __builtin_nanf("");
    while (r >= divisor) {
        float step = divisor;
        while (step <= r * 0.5f) step *= 2;
        r -= step;
    }
    return a < 0 ? -r : r;
}
// Same reductions and series as dynamics/port.cpp, which the 3D profile
// links for Bullet, so both profiles agree on the last bits.
inline float mathSin(float x) {
    if (__builtin_fabsf(x) > MATH_PI) x = mathFmod(x, 2 * MATH_PI);
    if (x > MATH_PI) x -= 2 * MATH_PI;
    if (x < -MATH_PI) x += 2 * MATH_PI;
    if (x > MATH_PI / 2) x = MATH_PI - x;
    if (x < -MATH_PI / 2) x = -MATH_PI - x;
    float u = x * x;
    if (__builtin_fabsf(x) < .2f) return x + x * u * (-1.f / 6 + u * (1.f / 120 - u / 5040));
    return x * (1 + u * (-1.f / 6 + u * (1.f / 120 + u * (-1.f / 5040 + u * (1.f / 362880 - u / 39916800)))));
}
inline float mathCos(float x) {
    if (__builtin_fabsf(x) > MATH_PI / 4) return mathSin(x + MATH_PI / 2);
    float u = x * x;
    return 1 + u * (-.5f + u * (1.f / 24 + u * (-1.f / 720 + u * (1.f / 40320 - u / 3628800))));
}
inline float mathAtan2(float y, float x) {
    float a = __builtin_fabsf(x), b = __builtin_fabsf(y);
    if (a == 0 && b == 0) return 0;
    float z = a < b ? a / b : b / a;
    if (x > 0 && z < .4f && a >= b) {
        float u = z * z;
        float series = 1.f / 3 - u * (1.f / 5 - u * (1.f / 7 - u * (1.f / 9 - u * (1.f / 11 - u * (1.f / 13 - u * (1.f / 15 - u / 17))))));
        float residual = __builtin_fmaf(-z, a, b) / a;
        float angle = z + (residual - z * u * series);
        return y < 0 ? -angle : angle;
    }
    bool shift = z > 0.414213562f;
    if (shift) z = (z - 1) / (z + 1);
    float u = z * z;
    float t = z * (1 - u * (1.f / 3 - u * (1.f / 5 - u * (1.f / 7 - u * (1.f / 9 - u / 11)))));
    if (shift) t += MATH_PI / 4;
    if (a < b) t = MATH_PI / 2 - t;
    if (x < 0) t = MATH_PI - t;
    return y < 0 ? -t : t;
}
inline float mathSqrt(float x) { return vectorRoot(x); }
inline float mathLog(float x) {
    if (__builtin_isnan(x) || x < 0) return __builtin_nanf("");
    if (x == 0) return -__builtin_inff();
    if (__builtin_isinf(x)) return x;
    uint32_t bits;
    __builtin_memcpy(&bits, &x, 4);
    int e = int((bits >> 23) & 255) - 127;
    if (e == -127) { // subnormal
        x *= 8388608.f;
        __builtin_memcpy(&bits, &x, 4);
        e = int((bits >> 23) & 255) - 127 - 23;
    }
    bits = (bits & 0x807fffff) | 0x3f800000; // m in [1, 2)
    float m;
    __builtin_memcpy(&m, &bits, 4);
    if (m > 1.41421356f) { m *= .5f; e += 1; }
    float s = (m - 1) / (m + 1), s2 = s * s;
    float atanh = s * (1 + s2 * (1.f / 3 + s2 * (1.f / 5 + s2 * (1.f / 7 + s2 * (1.f / 9 + s2 * (1.f / 11 + s2 / 13))))));
    return (2 * atanh + e * 0.693145751953125f) + e * 1.428606765330187e-06f;
}
inline float mathLdexp(int k) {
    uint32_t bits = uint32_t(k + 127) << 23;
    float s;
    __builtin_memcpy(&s, &bits, 4);
    return s;
}
inline float mathExp(float x) {
    if (x > 88.7228f) return __builtin_inff();
    if (x < -103.9721f) return 0;
    float kf = x * 1.4426950408889634f;
    int k = int(kf < 0 ? kf - .5f : kf + .5f);
    float r = x - k * 0.693145751953125f - k * 1.428606765330187e-06f;
    // 2^r - 1 for |r| <= ln2/2.
    float p = r * (1 + r * (.5f + r * (1.f / 6 + r * (1.f / 24 + r * (1.f / 120 + r * (1.f / 720 + r / 5040))))));
    if (k >= -126) return (1 + p) * mathLdexp(k);
    return (1 + p) * mathLdexp(k + 126) * 1.1754943508222875e-38f; // subnormal range
}
inline float mathPow(float x, float y) {
    if (__builtin_isnan(x)) return x;
    if (y == 0) return 1;
    if (x == 1) return 1;
    if (x == 0) return y > 0 ? 0 : __builtin_inff();
    if (x < 0) {
        if (__builtin_fabsf(y) >= 2147483648.f || y != mathFloor(y)) return __builtin_nanf("");
        float r = mathPow(-x, y);
        return int(y) & 1 ? -r : r;
    }
    if (y == mathFloor(y) && __builtin_fabsf(y) <= 64) {
        int n = int(__builtin_fabsf(y));
        float r = 1;
        while (n) {
            if (n & 1) r *= x;
            x *= x;
            n >>= 1;
        }
        return y < 0 ? 1 / r : r;
    }
    return mathExp(y * mathLog(x));
}
inline float mathEase(float x, float c) {
    if (x < 0) x = 0; else if (x > 1) x = 1;
    if (c > 0) return c < 1 ? 1 - mathPow(1 - x, 1 / c) : mathPow(x, c);
    if (c < 0) return 2 * x < 1 ? mathPow(2 * x, -c) * .5f : (1 - mathPow(2 - 2 * x, -c)) * .5f + .5f;
    return 0;
}
// Godot 4 wrapf(): the result keeps the sign of the divisor.
inline float mathWrap(float value, float low, float high) {
    float range = high - low;
    if (!range) return low;
    return value - range * mathFloor((value - low) / range);
}
inline float mathAngleDifference(float from, float to) { return mathWrap(to - from, -MATH_PI, MATH_PI); }
inline float lo(float a, float b) { return a < b ? a : b; }
inline float hi(float a, float b) { return a > b ? a : b; }
inline float mathMoveToward(float from, float to, float delta) {
    float distance = to - from;
    if (__builtin_fabsf(distance) <= delta) return to;
    return from + (distance < 0 ? -delta : delta);
}
// Godot 4 fposmod()/posmod(): the remainder takes the sign of the divisor.
inline float mathPosmod(float a, float b) {
    float r = mathFmod(a, b);
    if (r < 0 ? b > 0 : r > 0 && b < 0) r += b;
    return r;
}
inline int mathPosmod(int a, int b) { return (a % b + b) % b; }

V mathCall(V base, int method, const Args &args) {
    V a = args.a[0], b = args.a[1], c = args.a[2];
    bool vector = base.vector();
    if (!vector) {
        // Array.min(), String.length() and friends are not vector calls.
        switch (method) {
        case M_min: case M_max: case M_length: case M_distance_squared_to: case M_direction_to:
        case M_dot: case M_cross: case M_angle: case M_angle_to: case M_angle_to_point: case M_rotated:
            fail(32);
            return {};
        }
    }
    switch (method) {
    case M_maxf: return number(a.real() > b.real() ? a.real() : b.real());
    case M_minf: return number(a.real() < b.real() ? a.real() : b.real());
    case M_clampf: return number(a.real() < b.real() ? b.real() : a.real() > c.real() ? c.real() : a.real());
    case M_absf: return number(__builtin_fabsf(a.real()));
    case M_absi: return integer(a.num() < 0 ? -a.num() : a.num());
    case M_abs:
    case M_sign: {
        // abs()/sign() are utilities too: the vector arrives as the argument.
        V v = vector ? base : a;
        if (v.t == INT) // ints keep their type, as in Godot 4
            return integer(method == M_abs ? (v.i < 0 ? -v.i : v.i) : (v.i > 0) - (v.i < 0));
        float x = v.t == REAL || v.vector() ? v.x : v.real(), y = v.y;
        if (method == M_abs) {
            x = __builtin_fabsf(x);
            y = __builtin_fabsf(y);
        } else {
            x = (x > 0) - (x < 0);
            y = (y > 0) - (y < 0);
        }
        if (v.vector()) return vec(x, y, v.t);
        return number(x);
    }
    case M_signf: return number((a.real() > 0) - (a.real() < 0));
    case M_sqrt: return number(mathSqrt(a.real()));
    case M_sin: return number(mathSin(a.real()));
    case M_cos: return number(mathCos(a.real()));
    case M_tan: {
        float cs = mathCos(a.real());
        return cs ? number(mathSin(a.real()) / cs) : mathNaN();
    }
    case M_atan: return number(mathAtan2(a.real(), 1.f));
    case M_atan2: return number(mathAtan2(a.real(), b.real()));
    case M_asin:
        return a.real() < -1 || a.real() > 1 ? mathNaN() : number(mathAtan2(a.real(), mathSqrt(1 - a.real() * a.real())));
    case M_acos:
        return a.real() < -1 || a.real() > 1 ? mathNaN() : number(mathAtan2(mathSqrt(1 - a.real() * a.real()), a.real()));
    case M_floorf: return number(mathFloor(a.real()));
    case M_ceilf: return number(mathCeil(a.real()));
    case M_roundf: return number(mathRound(a.real()));
    case M_floor: return vector ? vec(mathFloor(base.x), mathFloor(base.y)) : a.t == INT ? a : number(mathFloor(a.real()));
    case M_ceil: return vector ? vec(mathCeil(base.x), mathCeil(base.y)) : a.t == INT ? a : number(mathCeil(a.real()));
    case M_round: return vector ? vec(mathRound(base.x), mathRound(base.y)) : a.t == INT ? a : number(mathRound(a.real()));
    case M_lerpf: return number(a.real() + (b.real() - a.real()) * c.real());
    case M_lerp:
        if (base.t == COLOR) return mixColor(base, a, b.real());
        if (vector) return vec(base.x + (a.x - base.x) * b.real(), base.y + (a.y - base.y) * b.real());
        return number(a.real() + (b.real() - a.real()) * c.real());
    case M_move_toward:
        if (vector) {
            float dx = a.x - base.x, dy = a.y - base.y;
            float dist = vectorRoot(dx * dx + dy * dy), step = b.real();
            if (dist <= step || dist < 1e-12f) return a;
            float s = step / dist;
            return vec(base.x + dx * s, base.y + dy * s);
        }
        return number(mathMoveToward(a.real(), b.real(), c.real()));
    case M_deg_to_rad: return number(a.real() * .017453292519943295f);
    case M_rad_to_deg: return number(a.real() * 57.29577951308232f);
    case M_pow: return number(mathPow(a.real(), b.real()));
    case M_exp: return number(mathExp(a.real()));
    case M_log: return number(mathLog(a.real()));
    case M_fmod: return number(mathFmod(a.real(), b.real()));
    case M_fposmod: return number(mathPosmod(a.real(), b.real()));
    case M_posmod:
        if (!b.num()) { fail(30); return {}; }
        return integer(mathPosmod(a.num(), b.num()));
    case M_snapped:
        if (vector)
            return vec(a.x ? mathFloor(base.x / a.x + .5f) * a.x : base.x, a.y ? mathFloor(base.y / a.y + .5f) * a.y : base.y);
        if (a.t == INT && b.t == INT)
            return b.num() ? integer(int(mathFloor(float(a.num()) / float(b.num()) + .5f)) * b.num()) : a;
        return b.real() ? number(mathFloor(a.real() / b.real() + .5f) * b.real()) : number(a.real());
    case M_is_equal_approx:
        if (vector)
            return boolean(__builtin_fabsf(base.x - a.x) < 1e-5f && __builtin_fabsf(base.y - a.y) < 1e-5f);
        return boolean(__builtin_fabsf(a.real() - b.real()) < 1e-5f);
    case M_rotate_toward: {
        float from = a.real(), d = mathAngleDifference(from, b.real()), delta = c.real();
        return number(d < 0 ? hi(from + d, from - delta) : lo(from + d, from + delta));
    }
    case M_from_angle: return vec(mathCos(a.real()), mathSin(a.real()));
    case M_lerp_angle: return number(a.real() + mathAngleDifference(a.real(), b.real()) * c.real());
    case M_angle_difference: return number(mathAngleDifference(a.real(), b.real()));
    case M_ease: return number(mathEase(a.real(), b.real()));
    case M_length: return number(vectorRoot(base.x * base.x + base.y * base.y));
    case M_distance_squared_to: {
        float dx = base.x - a.x, dy = base.y - a.y;
        return number(dx * dx + dy * dy);
    }
    case M_direction_to: {
        float dx = a.x - base.x, dy = a.y - base.y, len = vectorRoot(dx * dx + dy * dy);
        return len > 0 ? vec(dx / len, dy / len) : vec();
    }
    case M_dot: return number(base.x * a.x + base.y * a.y);
    case M_cross: return number(base.x * a.y - base.y * a.x);
    case M_angle: return number(mathAtan2(base.y, base.x));
    case M_angle_to: return number(mathAtan2(base.x * a.y - base.y * a.x, base.x * a.x + base.y * a.y));
    case M_angle_to_point: return number(mathAtan2(a.y - base.y, a.x - base.x));
    case M_rotated: {
        float cs = mathCos(a.real()), sn = mathSin(a.real());
        return vec(base.x * cs - base.y * sn, base.x * sn + base.y * cs);
    }
    case M_min: return vec(lo(base.x, a.x), lo(base.y, a.y), base.t);
    case M_max: return vec(hi(base.x, a.x), hi(base.y, a.y), base.t);
    default:
        fail(32);
    }
    return {};
}
#endif
