#pragma once
#include "../../core/math.h"

// Componentes no espaco do Godot. Vector2 sempre usa z = 0.
struct GDVector {
    float x, y, z;
    GDVector operator+(GDVector b) const { return {x+b.x, y+b.y, z+b.z}; }
    GDVector operator-(GDVector b) const { return {x-b.x, y-b.y, z-b.z}; }
    GDVector operator*(float k) const { return {x*k, y*k, z*k}; }
    float length_squared() const { return x*x + y*y + z*z; }
    float length() const { return c3d::root(length_squared()); }
    GDVector normalized() const {
        const float n = length();
        return n > 0 ? *this * (1.0f/n) : GDVector{};
    }
    bool operator==(GDVector b) const { return x == b.x && y == b.y && z == b.z; }
    bool operator!=(GDVector b) const { return !(*this == b); }
    float dot(GDVector b) const { return x*b.x + y*b.y + z*b.z; }
    float distance_squared_to(GDVector b) const { return (b-*this).length_squared(); }
    float distance_to(GDVector b) const { return (b-*this).length(); }
    GDVector direction_to(GDVector b) const { return (b-*this).normalized(); }
    GDVector lerp(GDVector b, float t) const { return *this + (b-*this)*t; }
    GDVector move_toward(GDVector b, float step) const {
        const float d = distance_to(b);
        return d <= step || d < 1e-5f ? b : lerp(b, step/d);
    }
    c3d::Vec world() const { return {-z, -x, y}; }
};

#include "astar.h"

static inline GDVector gdPosition(c3d::Vec p) { return {-p.y, p.z, -p.x}; }
static inline float gdLerp(float a, float b, float t) { return a + (b-a)*t; }

// CLRN sem libm. Reduzir a +/-pi/8 antes da serie de atan.
static inline float gdAtan2(float y, float x) {
    constexpr float pi = 3.14159265f;
    float a = c3d::size(x), b = c3d::size(y);
    if (a == 0 && b == 0) return 0;
    float t = c3d::min(a,b) / c3d::max(a,b);
    const bool shift = t > 0.41421356f;
    if (shift) t = (t-1)/(t+1);
    const float q = t*t;
    float angle = t * (1 - q*(1.0f/3 - q*(1.0f/5 - q*(1.0f/7 - q/9))));
    if (shift) angle += pi/4;
    if (b > a) angle = pi/2 - angle;
    if (x < 0) angle = pi - angle;
    return y < 0 ? -angle : angle;
}

struct GDTimer {
    float wait, left;
    bool running;
    void start(float seconds = -1) {
        if (seconds > 0) wait = seconds;
        left = wait;
        running = true;
    }
    void stop() { running = false; left = 0; }
    bool tick(float seconds, bool once) {
        if (!running || seconds <= 0) return false;
        left -= seconds;
        if (left > 0.000001f) return false;
        if (once) stop();
        else left += wait; // Um timeout por quadro, preservando o saldo.
        return true;
    }
};

// Distancia do segmento vertical da capsula ate uma caixa ou o centro da esfera.
static inline bool gdOverlap(c3d::Vec pos, GDVector center, GDVector half, float stem, float radius) {
    const float dx = c3d::max(0.0f, c3d::size(-pos.y - center.x) - half.x);
    const float dy = c3d::max(0.0f, c3d::size(pos.z - center.y) - half.y - stem);
    const float dz = c3d::max(0.0f, c3d::size(-pos.x - center.z) - half.z);
    return dx*dx + dy*dy + dz*dz <= radius*radius;
}

#include "../celeros/celer_screen.h"

// Compor depois das duas metades do rasterizador e antes da troca de buffers.
static inline void gdBox(CelerScreen& screen, int x0, int y0, int x1, int y1, uint16_t color) {
    using Pair = uint32_t __attribute__((may_alias));
    const uint32_t fill = uint32_t(color) * 65537u;
    for (int y = y0; y < y1; ++y) {
        auto* row = screen.px + y * screen.stride;
        int x = x0;
        if (x < x1 && (reinterpret_cast<uintptr_t>(row+x) & 2)) row[x++] = color;
        for (; x+8 <= x1; x += 8) {
            auto* words = reinterpret_cast<Pair*>(row+x);
            words[0] = words[1] = words[2] = words[3] = fill;
        }
        for (; x < x1; ++x) row[x] = color;
    }
}

template<class Mark>
static inline void gdMovingBox(CelerScreen& screen, GDVector pos, float ox, float oy,
                               int w, int h, uint16_t color, Mark mark) {
    const float x = pos.x + ox, y = pos.y + oy;
    // Testar em ponto flutuante antes da conversao, inclusive para NaN.
    if (!(x > -w && y > -h && x < 1024 && y < 600)) return;
    const int left = c3d::floorInt(x + 0.5f), top = c3d::floorInt(y + 0.5f);
    const int l = c3d::max(0,left), t = c3d::max(0,top);
    const int r = c3d::min(1024,left+w), b = c3d::min(600,top+h);
    gdBox(screen, l,t,r,b,color);
    if (l < r && t < b) mark(l,t,r,b);
}
// Faixas do HUD nas coordenadas fisicas do painel. A mascara de cobertura
// inclui apenas blocos inteiros de ColorRects permanentes. Composicao na
// ordem da cena, inclusive quando um marcador cruza um texto.
template<class State>
struct GDOverlay {
    State& s;
    CelerScreen& screen;
    const int tw, th;
    GDOverlay(State& state, CelerScreen& output)
        : s(state), screen(output), tw((s.pixelScale == 1 ? 16 : 8)*s.pixelScale),
          th(C3D_STRIP_HEIGHT*s.pixelScale) {}

    static uint64_t mask(int a, int b) {
        // RV32 sem auxiliares de deslocamento de 64 bits.
        const uint32_t left = ~0u << (a & 31), right = ~0u >> (31 - (b & 31));
        const uint32_t lo = a >= 32 ? 0 : b < 32 ? left & right : left;
        const uint32_t hi = b < 32 ? 0 : a >= 32 ? left & right : right;
        return uint64_t(hi) << 32 | lo;
    }
    // Um Label mudou antes da pintura. Restaurar a area antiga nos dois
    // buffers, inclusive se o novo texto for vazio ou mais curto.
    static void invalidate(State& state, int l, int t, int r, int b) {
        if (!state.valid || !state.pixelScale) return; // proximo quadro integral
        const int width = state.pixelScale == 1 ? 16 : 8*state.pixelScale;
        const int height = C3D_STRIP_HEIGHT*state.pixelScale;
        const auto bits = mask((l+state.trimX)/width,(r-1+state.trimX)/width);
        for (int i=t/height; i<=(b-1)/height; ++i) {
            state.overlay[0][i] |= bits;
            state.overlay[1][i] |= bits;
        }
    }
    // Only whole tiles under an opaque panel can skip the RGB transfer.
    // Page changes already invalidate both buffers, including on close.
    static uint64_t covered(const State& state, int strip, int l, int t, int r, int b) {
        if (state.screen->w != 1024 || state.screen->h != 600) return 0;
        const int height = C3D_STRIP_HEIGHT*state.pixelScale;
        if (strip*height < t || (strip+1)*height > b) return 0;
        const int width = state.pixelScale == 1 ? 16 : 8*state.pixelScale;
        const int first = (l+state.trimX+width-1)/width, end = (r+state.trimX)/width;
        return first < end ? mask(first,end-1) : 0;
    }
    void protect(int l, int t, int r, int b) {
        if (!s.refreshHud) return;
        const int first = (l+s.trimX+tw-1)/tw, end = (r+s.trimX)/tw;
        if (first >= end) return;
        const uint64_t bits = mask(first,end-1);
        for (int i = (t+th-1)/th; i < b/th; ++i) s.cover[i] |= bits;
    }
    uint64_t columns(int l, int r) const {
        return mask((l+s.trimX)/tw,(r-1+s.trimX)/tw);
    }
    void mark(int l, int t, int r, int b) {
        const uint64_t bits = columns(l,r);
        for (int i = t/th; i <= (b-1)/th; ++i) {
            s.overlay[s.slot][i] |= bits;
            s.dirty[i] |= bits;
        }
    }
    bool touched(int l, int t, int r, int b) const {
        if (s.refreshHud) return true;
        const uint64_t bits = columns(l,r);
        for (int i = t/th; i <= (b-1)/th; ++i) if (bits & s.dirty[i]) return true;
        return false;
    }
    __attribute__((noinline)) void box(int l, int t, int r, int b, uint16_t color) {
        if (s.refreshHud) { gdBox(screen,l,t,r,b,color); return; }
        const uint64_t bits = columns(l,r);
        for (int i = t/th; i <= (b-1)/th; ++i) {
            uint64_t todo = bits & s.dirty[i];
            while (todo) {
                const int a = __builtin_ctzll(todo);
                const uint64_t rest = ~(todo >> a);
                const int z = a + (rest ? __builtin_ctzll(rest) : 64);
                gdBox(screen,c3d::max(l,a*tw-s.trimX),c3d::max(t,i*th),
                      c3d::min(r,z*tw-s.trimX),c3d::min(b,(i+1)*th),color);
                todo &= ~mask(a,z-1);
            }
        }
    }
};
template<class Hud>
static inline void gdText(Hud& hud, const uint32_t* spans, int count, uint16_t color) {
    for (int k = 0; k < count; ++k) {
        const uint32_t span = spans[k];
        const int x = (span >> 11) & 1023, y = span >> 21;
        hud.box(x,y,x+int(span & 2047),y+1,color);
    }
}

// Algarismos pre-rasterizados. Evitar divisao de 64 bits no modulo CLRN.
template<class Hud>
static inline void gdInteger(Hud& hud, int64_t value, const uint32_t* runs,
                             const int* offsets, int left, int right, int top,
                             int advance, int height, int align, uint16_t color) {
    uint64_t n = value < 0 ? 0 - uint64_t(value) : uint64_t(value);
    int digits[20], len = 0;
    if (value < 0) digits[len++] = 10;
    static constexpr uint64_t powers[] = {
        1000000000000000000ull,100000000000000000ull,10000000000000000ull,1000000000000000ull,
        100000000000000ull,10000000000000ull,1000000000000ull,100000000000ull,10000000000ull,
        1000000000,100000000,10000000,1000000,100000,10000,1000,100,10,1};
    for (auto unit : powers) {
        int digit = 0;
        while (n >= unit) { n -= unit; ++digit; }
        if (digit || len > int(value < 0) || unit == 1) digits[len++] = digit;
    }
    int x = left + (right-left-advance*len+1)*align/2;
    for (int i = 0; i < len; ++i, x += advance) {
        const int d = digits[i];
        for (int j = offsets[d]; j < offsets[d+1]; ++j) {
            const uint32_t span = runs[j];
            const int y = top + (span >> 21) + (d == 10 ? height/2 : 0);
            if (y >= top + height) continue;
            const int start = x + int((span >> 11) & 1023);
            const int a = c3d::max(start,left), b = c3d::min(right,start+int(span & 2047));
            if (a < b) hud.box(a,y,b,y+1,color);
        }
    }
}

// Uma trajetoria independente por articulacao. O pivo 0 permanece no
// emissor e a esfera gravada no pacote cobre a extensao do movimento.
struct GDParticle {
    c3d::Vec origin, velocity;
    float phase;
};

template<class State, unsigned N>
static inline void gdEmit(State& s, int slot, const GDParticle (&items)[N], c3d::Vec gravity,
                          float lifetime, float speed, float preprocess, bool once) {
    static_assert(N <= 23);
    auto& object = s.object[slot];
    auto* joints = s.joint[slot];
    const float cycles = (object.time*speed + preprocess) / lifetime;
    object.worldScale = 1;
    joints[0] = {{1,0,0},{0,1,0},{0,0,1},object.pos};
    for (unsigned j = 0; j < N; ++j) {
        const GDParticle& p = items[j];
        const float age = cycles - p.phase;
        if (age < 0 || (once && age >= 1)) {
            joints[j+1] = {}; // Triangulos sem area antes de nascer e depois de expirar.
            continue;
        }
        const float t = (age - c3d::floorInt(age)) * lifetime;
        joints[j+1] = joints[0];
        joints[j+1].o = object.pos + p.origin + p.velocity*t + gravity*(0.5f*t*t);
    }
}

// A bounded foreground pass before the HUD. Restore only the tiles touched by
// each streak when its buffer comes back. All particles are analytic at tick30.
template<class Hud,class Climate>
static inline void gdPrecipitation(Hud& hud,const Climate& c,unsigned tick) {
    const int slant=c3d::clamp(int(-.4f*(c.z*hud.s.right.x+c.x*hud.s.right.y)),-5,5);
    for (int i=0;i<c.rain+c.snow;++i) {
        bool snow=i>=c.rain;
        unsigned seed=(i+1u)*2654435769u;
        seed^=seed>>15; seed*=2246822519u;
        int speed=(snow?3:15)+int((seed>>11)&(snow?3u:15u));
        int y=int(((seed>>16)+tick*speed)%612u);
        if (y>=588) continue;
        int x=int((seed+(c.drift>>4))&1023u);
        if (x<6 || x>=1018) continue;
        int length=snow?3:6+int((seed>>9)&3);
        int shift=snow?0:slant;
        for (int k=0;k<length;++k) {
            auto* row=hud.screen.px+(y+k)*hud.screen.stride+x+k*shift/length;
            // Average RGB565, including the green channel spanning both bytes.
            for (int j=0;j<(snow?3:1);++j) {
                const unsigned a=__builtin_bswap16(row[j]), b=snow?0xffffu:0xbefeu;
                row[j]=__builtin_bswap16((a&b)+(((a^b)&0xf7deu)>>1));
            }
        }
        hud.mark(x+c3d::min(0,shift),y,x+c3d::max(0,shift)+3,y+length);
    }
}
