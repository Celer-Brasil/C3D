// ---- Pintura
static const uint8_t kDither[4][4] = {{0,8,2,10},{12,4,14,6},{3,11,1,9},{15,7,13,5}};

static void draw(const State& s, Work& work, const Tri& t, int top, int bottom) {
    const int from = max(int(t.y0), top), to = min(int(t.y2), bottom);
    const uint32_t down = uint32_t(from - t.y0);
    uint32_t at[4], long0 = uint32_t(t.edge[0]) + uint32_t(t.slope[0]) * down;
    const int fields = t.kind == Shade ? 1 : 4;
    for (int i = 0; i < fields; ++i) at[i] = uint32_t(t.at[i]) + uint32_t(t.dy[i]) * down;
    int part = from < t.y1 ? 1 : 2;
    uint32_t side = uint32_t(t.edge[part]) + uint32_t(t.slope[part]) * uint32_t(from - (part == 1 ? t.y0 : t.y1));
    const uint32_t dz = uint32_t(t.dx[0]);
    for (int y = from; y < to; ++y) {
        if (part == 1 && y == t.y1) { part = 2; side = uint32_t(t.edge[2]); }
        // Teto: o primeiro centro de pixel a direita da borda.
        const int a = int((long0 + 0xffffu)) >> 16, b = int((side + 0xffffu)) >> 16;
        int x = max(min(a, b), 0);
        const int end = min(max(a, b), s.w);
        if (x < end) {
            uint32_t* px = work.px[y - top];
            const uint32_t step = uint32_t(x - t.x);
            uint32_t z = at[0] + dz * step;
            if (fields == 1) {
                for (; x < end; ++x, z += dz) if (z >> 14 >= px[x] >> 16) px[x] -= px[x] >> 2 & 0x39e7;
            } else {
                const uint32_t dr = uint32_t(t.dx[1]), dg = uint32_t(t.dx[2]), db = uint32_t(t.dx[3]);
                uint32_t r = at[1] + dr * step, g = at[2] + dg * step, bl = at[3] + db * step;
                const uint8_t* mix = kDither[y & 3];
                for (; x < end; ++x, z += dz, r += dr, g += dg, bl += db) {
                    const uint32_t near = z >> 14 & 0xffff;
                    if (near < px[x] >> 16) continue;
                    const uint32_t k = uint32_t(mix[x & 3]) << 15;
                    px[x] = near << 16 | (r + k) >> 19 << 11 | (g + (k >> 1)) >> 18 << 5 | (bl + k) >> 19;
                }
            }
        }
        long0 += uint32_t(t.slope[0]);
        side += uint32_t(t.slope[part]);
        for (int i = 0; i < fields; ++i) at[i] += uint32_t(t.dy[i]);
    }
}

static void paint(State& s, Work& work, int strip) {
    uint64_t mask = s.dirty[strip];
    const int top = strip * kStrip, bottom = min(top + kStrip, s.h);
    const int pitch = s.view ? int(s.room->w) : s.w;
    const int offX = (pitch - s.w) / 2, offY = s.cropY;
    for (uint64_t left = mask; left;) {
        const int a = __builtin_ctzll(left);
        const uint64_t rest = ~(left >> a);
        const int n = rest ? __builtin_ctzll(rest) : 64;
        const int x0 = a * kTile, x1 = min((a + n) * kTile, s.w);
        for (int y = top; y < bottom; ++y) {
            uint32_t* px = work.px[y - top];
            if (s.view) {
                const uint8_t* from = s.index + (y + offY) * pitch + offX;
                const uint16_t* far = s.depth + (y + offY) * pitch + offX;
                for (int x = x0; x < x1; ++x) px[x] = uint32_t(far[x]) << 16 | s.lut[from[x]];
            } else {
#ifdef C3D_DITHER_SKY
                const auto* row = s.sky[y];
                for (int x = x0; x < x1; x += 4) {
                    px[x] = row[0]; px[x+1] = row[1]; px[x+2] = row[2]; px[x+3] = row[3];
                }
#else
                const uint32_t tone = s.sky[y];
                for (int x = x0; x < x1; ++x) px[x] = tone;
#endif
            }
        }
        left = a + n >= 64 ? 0 : left >> (a + n) << (a + n);
    }
    for (uint32_t i = s.first[strip]; i < s.first[strip+1]; ++i) draw(s, work, s.batch[s.ref[i] >> 15].tri[s.ref[i] & 0x7fff], top, bottom);
    for (uint64_t left = mask; left;) {
        const int a = __builtin_ctzll(left);
        const uint64_t rest = ~(left >> a);
        const int n = rest ? __builtin_ctzll(rest) : 64;
        const int x0 = a * kTile, x1 = min((a + n) * kTile, s.w);
        for (int y = top; y < bottom; ++y) {
            const uint32_t* from = work.px[y - top];
            uint16_t* to = s.screen->px + s.screen->stride * y;
            int x = x0;
            if ((reinterpret_cast<uintptr_t>(to + x) & 3) == 0)
                for (; x + 1 < x1; x += 2) {
                    const uint32_t v = (from[x] & 0xffff) | from[x+1] << 16;
                    *reinterpret_cast<uint32_t*>(to + x) = (v >> 8 & 0x00ff00ffu) | (v & 0x00ff00ffu) << 8;
                }
            for (; x < x1; ++x) to[x] = swap(uint16_t(from[x]));
        }
        left = a + n >= 64 ? 0 : left >> (a + n) << (a + n);
    }
}

struct Half { State* s; int first; };
static void paintHalf(void* arg) {
    auto& h = *static_cast<Half*>(arg);
    // Faixas alternadas dividem bem o trabalho sem medir nada.
    for (int i = h.first; i * kStrip < h.s->h; i += 2) if (h.s->dirty[i]) paint(*h.s, h.s->work[h.first], i);
}

static void tones(State& s) {
    if (s.view && s.fadeDone != s.fade) {
        for (int i = 0; i < 256; ++i) {
            const uint32_t v = s.view->palette[i];
            const uint32_t r = (v >> 11) * uint32_t(s.fade) >> 8, g = (v >> 5 & 63) * uint32_t(s.fade) >> 8, b = (v & 31) * uint32_t(s.fade) >> 8;
            s.lut[i] = uint16_t(r << 11 | g << 5 | b);
        }
        s.fadeDone = s.fade;
        s.valid = 0;
    }
    // O ceu tambem e um fundo parado: so mudar de cor refaz a tela.
    const uint32_t key[4] = {s.skyTop, s.skyBottom, uint32_t(s.fade), uint32_t(s.h)};
    bool same = true;
    for (int i = 0; i < 4; ++i) { same &= key[i] == s.skyDone[i]; s.skyDone[i] = key[i]; }
    if (!same && !s.view) s.valid = 0;
    if (!s.view) for (int y = 0; y < s.h; ++y) {
        int c[3];
        for (int i = 0; i < 3; ++i) {
            const int a = int(s.skyTop >> (16 - 8*i) & 255), b = int(s.skyBottom >> (16 - 8*i) & 255);
            c[i] = (a + (b - a) * y / s.h) * s.fade >> 8;
        }
#ifdef C3D_DITHER_SKY
        for (int x = 0; x < 4; ++x) {
            const int d = kDither[y & 3][x] >> 1;
            s.sky[y][x] = pack565(min(c[0]+d,255), min(c[1]+(d>>1),255), min(c[2]+d,255));
        }
#else
        s.sky[y] = pack565(c[0], c[1], c[2]);
#endif
    }
}
