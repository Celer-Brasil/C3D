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
    c3d::Vec world() const { return {-z, -x, y}; }
};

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
    for (int y = y0; y < y1; ++y) {
        auto* row = screen.px + y * screen.stride;
        for (int x = x0; x < x1; ++x) row[x] = color;
    }
}
static inline void gdText(CelerScreen& screen, const uint32_t* spans, int count, uint16_t color) {
    for (int k = 0; k < count; ++k) {
        const uint32_t span = spans[k];
        auto* start = screen.px + (span >> 21) * screen.stride + ((span >> 11) & 1023);
        for (unsigned j = 0; j < (span & 2047); ++j) start[j] = color;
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
