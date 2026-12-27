#define C3D_BG_WIDTH 160
#define C3D_BG_HEIGHT 120
#include "host.h"

int main(int argc, char** argv) {
    Host h(160, 120);
    const auto room = c3d::kArena + 65536;
    if (argc != 3 || !h.file(argv[1], c3d::kArena) || !h.file(argv[2], room)) return 1;
    if (h.set(SetPack, c3d::kArena) != 2 || h.set(SetRoom, room) != 1 ||
        h.set(SetView, 1) || !h.set(SetView, 0)) return 2;
    h.set(SetAmbient, 0xffffff);
    h.set(SetMesh, 0);
    for (int frame = 0; frame < 5; ++frame) {
        if (frame == 3) h.set(SetMesh, -1);
        const auto* pixels = h.draw(16);
        if (!pixels) return 3;
        int visible = 0;
        for (int i = 0; i < h.w * h.h; ++i) {
            if (pixels[i] == 0) continue;
            if (i % h.w < 80) return 4;
            ++visible;
        }
        // Both buffers must lose the object once it is removed.
        if (frame < 3 ? visible < 100 : visible != 0) return 5;
    }
    return 0;
}
