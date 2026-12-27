// Free camera regression and offline preview. The first two meshes need a clip.
#include "host.h"
#include <cmath>

static bool prepare(Host& h, const std::string& path) {
    if (!h.file(path, c3d::kArena) || h.set(SetPack, c3d::kArena) < 2) return false;
    h.set(SetSkyTop, 0x10213e);
    h.set(SetSkyBottom, 0x78c8da);
    h.set(SetAmbient, 0x808ca8);
    h.set(SetLightX, 2000);
    h.set(SetLightY, -3000);
    h.set(SetLightZ, 4000);
    h.set(SetLightColor, 0xffe0b0);
    h.set(SetLightPower, 9000);
    h.set(SetFog, 0x78c8da);
    h.set(SetFogFar, 14000);
    h.set(SetFocal, 900);
    for (int i = 0; i < 4; ++i) {
        if (!h.set(SetMesh, i % 2, i)) return false;
        const int x[] = {384, 0, -384, 0}, y[] = {0, 384, 0, -384};
        h.set(SetXY, (x[i] & 0xffff) | y[i] * 65536, i);
        h.set(SetYaw, (i + 1) * 16384, i);
        h.set(SetClip, 0, i);
        h.set(SetShadow, 350, i);
    }
    return true;
}

int main(int argc, char** argv) {
    if (argc != 2) {
        std::fprintf(stderr, "Usage: %s <directory containing models.bin>\n", argv[0]);
        return 2;
    }
    const std::string folder(argv[1]);
    Host partial(800, 600), full(800, 600);
    for (Host* h : {&partial, &full}) {
        if (!prepare(*h, folder + "/models.bin")) return 2;
    }
    int peak = 0, dropped = 0, different = 0;
    for (int f = 0; f < 400; ++f) {
        // Cross the near plane and fly through the meshes in the second half.
        const double a = .48 + f * .031, d = f < 200 ? 4.6 : .2 + (f % 50) * .05;
        const double eye[] = {std::cos(a) * d, std::sin(a) * d, 2, 0, 0, .9};
        for (Host* h : {&partial, &full}) {
            for (int i = 0; i < 6; ++i) h->set(SetEyeX + i, int(eye[i] * 1000));
            if (!h->draw(21, h == &full)) return 3;
        }
        different += partial.buffer[f & 1] != full.buffer[f & 1];
        peak = c3d::max(peak, int(core_get(partial.memory.data(), 0, 0)));
        dropped += core_get(partial.memory.data(), 2, 0);
        if (!f && !partial.save((folder + "/../livre.ppm").c_str())) return 4;
    }
    std::printf("400 frames, peak %d triangles, %d mismatches, %d drops\n", peak, different, dropped);
    return !peak || different || dropped;
}
