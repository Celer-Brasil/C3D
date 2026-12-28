// Free camera regression and offline preview for the Orbit pack.
#define C3D_DITHER_SKY
#define C3D_SHADERS
#define C3D_REFLECTIONS
#define C3D_SKY_HORIZON
#define C3D_TEXTURE_TRIS 256
#include "host.h"
#include <cmath>
#include <chrono>

static bool prepare(Host& h, const std::string& path, bool water = true) {
    if (!h.file(path, c3d::kArena) || h.set(SetPack, c3d::kArena) < 2) return false;
    h.set(SetSkyTop, 0x3261a7);
    h.set(SetSkyBottom, 0xb7e6f2);
    h.set(SetAmbient, 0x667495);
    h.set(SetDirectionX, -333333);
    h.set(SetDirectionY, 666667);
    h.set(SetDirectionZ, -666667);
    h.set(SetLightKind, DirectionalLight);
    h.set(SetLightColor, 0xffe0b0);
    h.set(SetLightPower, 1200);
    h.set(SetLightX, 3000, 1);
    h.set(SetLightY, 2000, 1);
    h.set(SetLightZ, 3000, 1);
    h.set(SetDirectionX, -1500000, 1);
    h.set(SetDirectionY, -2000000, 1);
    h.set(SetDirectionZ, -2000000, 1);
    h.set(SetConeInner, 984808, 1);
    h.set(SetConeOuter, 913545, 1);
    h.set(SetLightKind, SpotLight, 1);
    h.set(SetLightColor, 0xff9955, 1);
    h.set(SetLightPower, 14000, 1);
    h.set(SetFog, 0xb7e6f2);
    h.set(SetFogFar, 14000);
    h.set(SetFocal, 900);
    for (int i = 0; i < 4; ++i) {
        if (!h.set(SetMesh, i % 2, i)) return false;
        const int x[] = {384, 0, -384, 0}, y[] = {0, 384, 0, -384};
        h.set(SetXY, (x[i] & 0xffff) | y[i] * 65536, i);
        h.set(SetYaw, (i + 1) * 16384, i);
        h.set(SetClip, 0, i);
        h.set(SetPlayback, i % 2 ? PingPong : Repeat, i);
        h.set(SetShadow, 450, i);
    }
    return !water || (h.set(SetMesh,2,4) && h.set(SetZ,75,4) && h.set(SetScale,4000,4) && h.set(SetShader,Water,4) && h.set(SetReflection,650,4));
}

// Compare identical paths on the desktop. No presentation or file I/O in the timing.
static int benchmark(const std::string& folder) {
    using Clock = std::chrono::steady_clock;
    const char* labels[] = {"off","on","on + water (detail 0)","on + water (detail 1)","on + water + reflections"};
    for (int pass = 0; pass < 5; ++pass) {
        Host h(800,600);
        if (!prepare(h,folder + "/models.bin",pass >= 2) || !h.set(SetTextures,pass)) return 2;
        if ((pass == 2 || pass == 3) && !h.set(SetReflection,0,4)) return 2;
        if (pass == 2 && !h.set(SetUniform+3,0,4)) return 2;
        Clock::time_point start;
        int count = 0;
        for (int i = -30; i < 600; ++i) {
            if (!i) start = Clock::now();
            const double a = .24435 + i*.031;
            const double eye[] = {std::cos(a)*4.822, std::sin(a)*4.822, 2.11, 0, 0, .45};
            for (int j = 0; j < 6; ++j) h.set(SetEyeX + j, int(eye[j]*1000));
            if (!h.draw(21) || core_get(h.memory.data(),2,0) || core_get(h.memory.data(),11,0) ||
                core_get(h.memory.data(),14,0) || !!core_get(h.memory.data(),13,0) != (pass == 4)) return 3;
            if (i >= 0) count += core_get(h.memory.data(),10,0);
        }
        const double us = std::chrono::duration<double,std::micro>(Clock::now()-start).count()/600;
        std::printf("Desktop 800x600, 600 frames, textures %s, %.1f us/frame, %.1f mapped/frame\n",
                    labels[pass],us,count/600.0);
        if (!!count != !!pass || !!core_get(h.memory.data(),12,0) != (pass >= 2)) return 4;
    }
    return 0;
}

int main(int argc, char** argv) {
    if (argc == 3 && !std::strcmp(argv[2],"--bench")) return benchmark(argv[1]);
    if (argc != 2) {
        std::fprintf(stderr, "Usage: %s <directory containing models.bin> [--bench]\n", argv[0]);
        return 2;
    }
    const std::string folder(argv[1]);
    Host partial(800, 600), full(800, 600);
    for (Host* h : {&partial, &full}) {
        if (!prepare(*h, folder + "/models.bin")) return 2;
    }
    int peak = 0, dropped = 0, different = 0, mapped = 0, fallback = 0, reflected = 0, mirrorDrops = 0;
    for (int f = 0; f < 400; ++f) {
        // Cross the near plane and fly through the meshes in the second half.
        const double a = .24435 + f * .031, d = f < 200 ? 4.822 : .2 + (f % 50) * .05;
        const double eye[] = {std::cos(a) * d, std::sin(a) * d, f < 200 ? 2.11 : 2, 0, 0, f < 200 ? .45 : .9};
        for (Host* h : {&partial, &full}) {
            for (int i = 0; i < 6; ++i) h->set(SetEyeX + i, int(eye[i] * 1000));
            if (f % 75 == 25 && !h->set(SetRipple,110 << 24,4)) return 3;
            if (!h->draw(21, h == &full)) return 3;
        }
        different += partial.buffer[f & 1] != full.buffer[f & 1];
        peak = c3d::max(peak, int(core_get(partial.memory.data(), 0, 0)));
        dropped += core_get(partial.memory.data(), 2, 0);
        mapped = c3d::max(mapped, int(core_get(partial.memory.data(), 10, 0)));
        fallback += core_get(partial.memory.data(), 11, 0);
        reflected = c3d::max(reflected,int(core_get(partial.memory.data(),13,0)));
        mirrorDrops += core_get(partial.memory.data(),14,0);
        if (!f && !partial.save((folder + "/../livre.ppm").c_str())) return 4;
    }
    std::printf("400 frames, peak %d triangles, %d mismatches, %d drops\n", peak, different, dropped);
    std::printf("peak %d textured triangles, %d fallbacks\n", mapped, fallback);
    std::printf("peak %d reflected triangles, %d reflection drops\n",reflected,mirrorDrops);
    return !peak || different || dropped || fallback || !reflected || mirrorDrops;
}
