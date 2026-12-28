#pragma once
#include "math.h"

// Funcoes do shader Water compartilhadas pelos dois rasterizadores.
// Coordenadas em metros, tempo em segundos, Z para cima.
namespace c3d::water {
// Campo periodico compartilhado de 4 KiB. Duas leituras por fragmento.
inline void initRipples(int8_t (&field)[4096]) {
    for (int y = 0; y < 64; ++y) for (int x = 0; x < 64; ++x) {
        const int a = x*1024, b = y*1024;
        const int warp = toInt(9200*sine(a+b) + 5300*sine(3*a-b));
        field[y*64+x] = int8_t(23*sine(a+3*b+warp) + 11*sine(2*a-5*b+warp) +
                                       6*sine(5*a+7*b) + 4*sine(11*a-9*b));
    }
}

inline void palette(uint16_t (&out)[256], uint32_t deep, uint32_t crest,
                    uint32_t horizon, int fade = 256) {
    for (int i = 0; i < 256; ++i) {
        const auto channel = [&](int shift) {
            const float a = float(deep >> shift & 255), b = float(crest >> shift & 255);
            const float sky = float(horizon >> shift & 255);
            float c = a + (b-a)*min(float(i)/155,1.0f);
            c += (sky-c)*clamp(float(i-145)/45,0.0f,1.0f);
            c += (255-c)*clamp(float(i-195)/19,0.0f,1.0f);
            return toInt(c*float(fade)*(1.0f/256));
        };
        out[i] = uint16_t((channel(16)>>3)<<11 | (channel(8)>>2)<<5 | (channel(0)>>3));
    }
}

struct Wave { Vec normal; float height; };
inline Wave displace(Vec& w, float time, float h, float f) {
    const int a = int16_t(toInt((w.x*26000+w.y*11000)*f - time*20480));
    const int b = int16_t(toInt((w.y*44000-w.x*16000)*f - time*28672));
    const float wave = 0.62f*sine(a) + 0.38f*sine(b);
    const float dx = 0.62f*cosine(a), dy = 0.38f*cosine(b);
    const Vec normal = unit({h*f*(1.534f*dy-2.493f*dx),-h*f*(1.055f*dx+4.218f*dy),1});
    w.z += wave*h;
    return {normal,wave};
}

inline float reflected(Vec eye, const Wave& wave) {
    const float grazing = 1-clamp(dot(eye,wave.normal),0.0f,1.0f);
    const float fresnel = grazing*grazing*grazing;
    return 16 + 122*fresnel + 37*wave.height;
}

// Blinn com expoente 64. direction segue o sentido dos raios.
inline float specular(Vec eye, Vec normal, Vec direction) {
    float glint = max(dot(normal,unit(eye-direction)),0.0f);
    for (int j = 0; j < 6; ++j) glint *= glint;
    return 130*glint;
}

// UV e fase em Q16.16 com repeticao a cada 64 amostras.
inline int ripple(const int8_t (&field)[4096], uint32_t u, uint32_t v, uint32_t phase) {
    const int r = field[((u+phase)>>16 & 63) | ((v-phase)>>10 & 4032)];
    const int q = field[((u-v-phase)>>16 & 63) | ((v+u+phase*2)>>10 & 4032)];
    return r+q;
}
} // namespace c3d::water
