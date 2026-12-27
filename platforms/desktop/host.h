#pragma once
/** Alvo de tela falso para rodar o nucleo no PC: SWP1 com dois buffers. */
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <memory>
#include "../../engine.cpp"

struct Host {
    // State contains aligned vertex batches. Keep the same alignment on the host.
    struct alignas(c3d::State) Block { unsigned char bytes[alignof(c3d::State)]; };
    static constexpr size_t capacity = 3328 * 1024;
    std::vector<Block> memory = std::vector<Block>(capacity / sizeof(Block));
    std::vector<uint16_t> buffer[2];
    int w, h, frame = 0;
    CelerVideo video{};
    uint8_t* at(uint32_t offset) { return reinterpret_cast<uint8_t*>(memory.data()) + offset; }
    Host(int width, int height) : w(width), h(height) {
        for (auto& b : buffer) b.assign(size_t(w) * h, 0x1234);
        set(0, 0);
    }
    uint32_t set(int op, int value, int index = 0) { return core_set(memory.data(), op | index << 8, value); }
    bool file(const std::string& path, uint32_t offset) {
        if (offset >= capacity) return false;
        FILE* f = fopen(path.c_str(), "rb");
        if (!f) return false;
        const size_t n = fread(at(offset), 1, capacity - offset, f);
        const bool complete = fgetc(f) == EOF && !ferror(f);
        fclose(f);
        return n > 0 && complete;
    }
    uint16_t* draw(int ms, bool forget = false) {
        auto& b = buffer[frame & 1];
        video = CelerVideo{sizeof(CelerVideo), 0, nullptr, nullptr, 0, 0};
        CelerScreen s{b.data(), w, w, h, 0, CELER_SCREEN_SWAP | CELER_SCREEN_VIDEO | (frame > 1 && !forget ? CELER_SCREEN_RETAINED : 2), nullptr, &video};
        ++frame;
        if (!core_frame(memory.data(), ms, &s)) return nullptr;
        return b.data();
    }
    bool save(const char* path) {
        if (!frame) return false;
        FILE* f = fopen(path, "wb");
        if (!f) return false;
        fprintf(f, "P6 %d %d 255\n", w, h);
        for (uint16_t v : buffer[(frame - 1) & 1]) {
            v = uint16_t(v << 8 | v >> 8);
            const unsigned char p[3] = {uint8_t((v >> 11) * 255 / 31), uint8_t((v >> 5 & 63) * 255 / 63), uint8_t((v & 31) * 255 / 31)};
            fwrite(p, 1, 3, f);
        }
        const bool ok = !ferror(f);
        return fclose(f) == 0 && ok;
    }
};
