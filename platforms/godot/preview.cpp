// Reproduzir o quadro do app sem a placa, na escala do main.js.
#define C3D_PREVIEW
#include "core.cpp"

int main(int argc, char** argv) {
    Host host(1024, 600);
    if (argc != 4 || !host.file(argv[1], kArena)) return 1;
    void* mem = host.memory.data();
    const auto advance = [&](int dt, int axes) {
        const uint32_t result = core_step(mem, dt, axes);
        if (result >> 8) std::printf("C3D_AUDIO %u %u\n", (result >> 1) & 127, result >> 8);
        animate(state(mem), dt * 0.001f);
        return result != 0;
    };
    int key, value;
    while (std::scanf("%d%d", &key, &value) == 2) {
        if (key == -1) {
            int axes;
            if (std::scanf("%d", &axes) != 1 || !advance(value, axes)) return 1;
        } else if (!host.set(key, key == SetPack ? int(kArena) : value)) {
            std::fprintf(stderr, "Comando C3D recusado: %d\n", key);
            return 1;
        }
    }
    CelerScreen screen{host.buffer[0].data(), host.w, host.w, host.h, 2, 2, nullptr, nullptr};
    int remaining = std::atoi(argv[3]);
    while (remaining > 0) {
        const int dt = min(remaining, 20);
        if (!advance(dt, 0)) return 1;
        remaining -= dt;
    }
    const unsigned cached = core_get(mem, 8, 0);
    std::printf("C3D: luz em cache=%u arena=%u bytes\n", cached, unsigned(kArena));
    if (std::getenv("C3D_NO_LIGHT_CACHE")) {
        for (auto& obj : state(mem).object) obj.baked = nullptr;
    }
#ifdef C3D_STATIC_LAYER
    if (std::getenv("C3D_NO_STATIC_LAYER")) state(mem).layerMask = 0;
#endif
    if (!core_frame(mem, 0, &screen)) return 1;
    std::printf("texturizados=%u fallback=%u\n", core_get(mem, 10, 0), core_get(mem, 11, 0));
    if (std::getenv("C3D_TRACE_STATE")) {
        const auto& s = state(mem);
        std::printf("C3D_SCENE %d %.6f %.6f %.6f\n", s.scripts.level, -s.eye.y, s.eye.z, -s.eye.x);
        for (int i = 0; i < kObjects; ++i) {
            const auto& o = s.object[i];
            if (o.mesh >= 0)
                std::printf("C3D_SLOT %d %.6f %.6f %.6f %d %.6f\n", i, -o.pos.y, -o.pos.x,
                            o.yaw / 10430.37835, int(s.slotVisible(i)), o.pos.z);
        }
    }
    if (std::getenv("C3D_TRACE_JOINTS")) {
        const auto& s = state(mem);
        for (int i = 0; i < kObjects; ++i) {
            const auto& obj = s.object[i];
            if (obj.mesh < 0) continue;
            const auto n = s.pack->mesh[obj.mesh].bones;
            for (unsigned j = 0; n > 1 && j < n; ++j) {
                const auto& p = s.joint[i][j].o;
                std::printf("C3D_JOINT %d %u %.6f %.6f %.6f\n", i, j, -p.y, p.z, -p.x);
            }
        }
    }
    host.frame = 1;
    const auto tris = core_get(mem, 0, 0);
    const auto dropped = core_get(mem, 2, 0);
    std::printf("C3D desktop: %u triangulos rasterizados, %u descartes por limite\n", tris, dropped);
    if (!host.save(argv[2])) return 1;
#ifdef C3D_STATIC_LAYER
    if (std::getenv("C3D_VERIFY_LAYER")) {
        // Comparar os blocos retidos com uma pintura completa da mesma pose.
        auto& s = state(mem);
        auto copy = host.memory;
        CelerScreen reference{host.buffer[1].data(), host.w, host.w, host.h, 2, 2, nullptr, nullptr};
        screen.flags = 0;
        unsigned worst = 0;
        for (int f = 0; f < 100; ++f) {
            const int axes = f < 50 ? -32767 * 65536 : 32767 * 65536;
            if (!advance(20, axes) || !core_frame(mem, 0, &screen) || !s.layerReady || s.dropped) return 1;
            std::memcpy(copy.data(), mem, kArena);
            s.layerMask = 0;
            s.layerReady = false;
            if (!core_frame(mem, 0, &reference) || s.dropped) return 1;
            std::memcpy(mem, copy.data(), kArena);
            unsigned diff = 0;
            for (size_t i = 0; i < host.buffer[0].size(); ++i)
                diff += host.buffer[0][i] != host.buffer[1][i];
            if (diff > worst) worst = diff;
        }
        std::printf("C3D_LAYER 100 %u\n", worst);
    }
#endif
    return 0;
}
