// ---- LZ4 (formato de bloco). Falha em vez de sair dos limites.
static bool expand(const uint8_t* in, uint32_t size, uint8_t* out, uint32_t length) {
    const uint8_t* end = in + size;
    uint8_t* const base = out;
    uint8_t* const stop = out + length;
    while (in < end) {
        const unsigned token = *in++;
        uint32_t n = token >> 4, more;
        if (n == 15) do { if (in >= end) return false; more = *in++; n += more; } while (more == 255);
        if (n > uint32_t(end - in) || n > uint32_t(stop - out)) return false;
        for (; n; --n) *out++ = *in++;
        if (in == end) break;
        if (end - in < 2) return false;
        const uint32_t back = in[0] | in[1] << 8;
        in += 2;
        n = token & 15;
        if (n == 15) do { if (in >= end) return false; more = *in++; n += more; } while (more == 255);
        n += 4;
        if (!back || back > uint32_t(out - base) || n > uint32_t(stop - out)) return false;
        const uint8_t* from = out - back;
        if (back >= 4) for (; n >= 4; n -= 4, out += 4, from += 4) __builtin_memcpy(out, from, 4);
        for (; n; --n) *out++ = *from++;
    }
    return out == stop;
}

static void aim(State& s) {
    s.fwd = unit(s.target - s.eye);
    s.right = unit(cross(s.fwd, {0,0,1}));
    s.up = cross(s.right, s.fwd);
}

/** Troca a camera fixa. O mapa de profundidade guarda, por linha, a segunda
 *  diferenca do 1/z: uma parede plana vira quase so zeros. */
static int openView(State& s, int index) {
    s.valid = 0;
    if (index < 0) { s.view = nullptr; return 1; }
    if (!s.room || uint32_t(index) >= s.room->views) return 0;
    const View& v = s.room->view[index];
    const auto* base = reinterpret_cast<const uint8_t*>(s.room);
    s.view = nullptr;
    const int w = int(s.room->w), h = int(s.room->h);
    const uint32_t n = w * h;
    if (!expand(base + v.color, v.colorSize, s.index, n)) return 0;
    auto* plane = reinterpret_cast<uint8_t*>(s.depth);
    if (!expand(base + v.depth, v.depthSize, plane, 2 * n)) return 0;
    for (int y = 0; y < h; ++y) {
        auto* row = s.depth + y * w;
        uint16_t value = 0, step = 0;
        for (int x = 0; x < w; ++x) { step = uint16_t(step + row[x]); value = uint16_t(value + step); row[x] = value; }
    }
    s.eye = {v.eye[0], v.eye[1], v.eye[2]};
    s.right = {v.right[0], v.right[1], v.right[2]};
    s.up = {v.up[0], v.up[1], v.up[2]};
    s.fwd = {v.fwd[0], v.fwd[1], v.fwd[2]};
    s.focal = v.focal;
    s.view = &v;
    s.fadeDone = -1;
#ifdef C3D_LANTERN
    s.lantern.fresh = s.lantern.stale = true;
#endif
    return 1;
}
