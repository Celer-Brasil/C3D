#pragma once
// Per visible span before scaling. A single vignette factor covers eight
// adjacent pixels. RGB565 and depth share a word, so preserve its upper half.
static inline void gdValley(uint32_t* row, int l, int r, int y, int w, int h,
                            const uint16_t* correction, float vignette) {
    const float v = (2*y+1-h) * (1.f/h);
    const float dx = 1.f/w;
    for (int i=l; i<r; i+=8) {
        const float u = (2*i+8-w)*dx;
        const float f = c3d::clamp((u*u+v*v-.15f)*(1.f/1.73f),0.f,1.f);
        const unsigned gain = 32u - unsigned(16.f*vignette*f*f*(3.f-2.f*f)+.5f);
        for (int j=i; j<c3d::min(i+8,r); ++j) {
            const unsigned p = row[j];
            const unsigned k = ((p>>4)&0xf00u) | ((p>>3)&0xf0u) | ((p>>1)&15u);
            unsigned color = (p + correction[k]) & 65535u;
            if (gain < 32) {
                const unsigned rb = (((color & 0xf81fu)*gain + 0x8010u)>>5) & 0xf81fu;
                color = rb | ((((color & 0x7e0u)*gain + 0x200u)>>5) & 0x7e0u);
            }
            row[j] = (p & 0xffff0000u) | color;
        }
    }
}
