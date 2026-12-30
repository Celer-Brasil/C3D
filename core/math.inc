static inline float root(float v) {
#ifdef __riscv
    asm("fsqrt.s %0,%0" : "+f"(v));
    return v;
#else
    return __builtin_sqrtf(v);
#endif
}
template <class T> static inline T min(T a, T b) { return a < b ? a : b; }
template <class T> static inline T max(T a, T b) { return a > b ? a : b; }
template <class T> static inline T clamp(T v, T lo, T hi) { return v < lo ? lo : v > hi ? hi : v; }
// Uma instrucao cada na FPU da placa; a conversao de la satura sozinha.
#ifdef __riscv
static inline int floorInt(float v) { int i; asm("fcvt.w.s %0,%1,rdn" : "=r"(i) : "f"(v)); return i; }
static inline int ceilInt(float v) { int i; asm("fcvt.w.s %0,%1,rup" : "=r"(i) : "f"(v)); return i; }
static inline int toInt(float v) { int i; asm("fcvt.w.s %0,%1,rtz" : "=r"(i) : "f"(v)); return i; }
static inline float lower(float a, float b) { asm("fmin.s %0,%0,%1" : "+f"(a) : "f"(b)); return a; }
static inline float upper(float a, float b) { asm("fmax.s %0,%0,%1" : "+f"(a) : "f"(b)); return a; }
#else
static inline float lower(float a, float b) { return a < b ? a : b; }
static inline float upper(float a, float b) { return a > b ? a : b; }
static inline int toInt(float v) { return v >= 2147483520.0f ? 2147483647 : v <= -2147483648.0f ? -2147483647 - 1 : int(v); }
static inline int floorInt(float v) { int i = toInt(v); return i - (v < float(i)); }
static inline int ceilInt(float v) { int i = toInt(v); return i + (v > float(i)); }
#endif
static inline float size(float v) { return __builtin_fabsf(v); }
static inline uint32_t cycles() {
#ifdef C3D_PROFILE_NS
    return uint32_t(C3D_PROFILE_NS());
#elif defined(__riscv)
    uint32_t v; asm volatile("rdcycle %0" : "=r"(v)); return v;
#else
    return 0;
#endif
}

/** Seno de um angulo de 16 bits (65536 = uma volta). */
static inline float sine(int angle) {
    float x = float(int16_t(angle)) * (1.0f / 32768.0f); // -1..1 = -pi..pi
    float y = 4.0f * x * (1.0f - (x < 0 ? -x : x));
    return y * (0.775f + 0.225f * (y < 0 ? -y : y));
}
static inline float cosine(int angle) { return sine(angle + 16384); }

struct Vec { float x, y, z; };
static inline Vec operator+(Vec a, Vec b) { return {a.x+b.x, a.y+b.y, a.z+b.z}; }
static inline Vec operator-(Vec a, Vec b) { return {a.x-b.x, a.y-b.y, a.z-b.z}; }
static inline Vec operator*(Vec a, float k) { return {a.x*k, a.y*k, a.z*k}; }
static inline float dot(Vec a, Vec b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
static inline Vec cross(Vec a, Vec b) { return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x}; }
static inline Vec unit(Vec a) { float n = dot(a,a); return n > 1e-12f ? a * (1.0f/root(n)) : Vec{0,0,1}; }

/** Colunas da rotacao mais a origem. */
struct Mat { Vec x, y, z, o; };
static inline Vec turn(const Mat& m, Vec v) { return m.x*v.x + m.y*v.y + m.z*v.z; }
static inline Vec place(const Mat& m, Vec v) { return turn(m,v) + m.o; }
static inline Mat operator*(const Mat& a, const Mat& b) { return {turn(a,b.x), turn(a,b.y), turn(a,b.z), place(a,b.o)}; }
/** Rz * Ry * Rx. */
static inline Mat euler(int rx, int ry, int rz, Vec o) {
    float a = sine(rx), b = cosine(rx), c = sine(ry), d = cosine(ry), e = sine(rz), f = cosine(rz);
    return {{f*d, e*d, -c}, {f*c*a - e*b, e*c*a + f*b, d*a}, {f*c*b + e*a, e*c*b - f*a, d*b}, o};
}
