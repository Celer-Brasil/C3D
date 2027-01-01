#include "rgb565.inc"
#ifdef C3D_LANTERN
#include "lantern.inc"
#endif

#ifdef C3D_LANTERN
static inline uint16_t* plain(State& s) { return s.lut[0]; }
#else
static inline uint16_t* plain(State& s) { return s.lut; }
#endif

// ---- Pintura
static const uint8_t kDither[4][4] = {{0,8,2,10},{12,4,14,6},{3,11,1,9},{15,7,13,5}};
static const uint32_t kDither15[4][4] = {
    {0u<<15,8u<<15,2u<<15,10u<<15}, {12u<<15,4u<<15,14u<<15,6u<<15},
    {3u<<15,11u<<15,1u<<15,9u<<15}, {15u<<15,7u<<15,13u<<15,5u<<15},
};

#if defined(C3D_TEXTURE_TRIS) && !defined(C3D_FLAT_MATERIALS)
#include "texture.inc"
#endif

#if defined(C3D_SWAY) && !defined(C3D_FLAT_MATERIALS)
// Separar o caso sem interpolacao de cores para manter arestas e plano
// de profundidade em registradores durante toda a faixa.
static inline void drawUniform(const Tri& t, Work& work, int top, int bottom, int width) {
    const int first = max(top,int(t.y0)), last = min(bottom,int(t.y2));
    const uint32_t down = first - t.y0;
    const uint32_t dx = t.dx[0], dy = t.dy[0], step = t.slope[0];
    uint32_t side = t.edge[0]+65535u + step*down;
    uint32_t origin = t.at[0]+dy*down - dx*uint32_t(t.x);
    uint32_t flat = t.dx[1];
#ifdef C3D_ATMOSPHERE
    if (work.lightFaces) flat = sun(work,flat);
#endif
    int y = first;
    while (y < last) {
        const int half = y < t.y1 ? 1 : 2;
        const int stop = half == 1 ? min(last,int(t.y1)) : last;
        const uint32_t change = t.slope[half];
        uint32_t edge = t.edge[half]+65535u + change*uint32_t(y-(half==1 ? t.y0 : t.y1));
        for (; y<stop; ++y, side+=step, edge+=change, origin+=dy) {
            const int a = int(side)>>16, b = int(edge)>>16;
            int x = max(0,min(a,b)), end = min(width,max(a,b));
            auto* row = work.px[y-top];
            uint32_t z = origin + dx*uint32_t(x);
            #pragma GCC unroll 4
            for (; x<end; ++x,z+=dx) {
                const uint32_t depth = (z<<2) & 0xffff0000u;
                if (row[x] <= (depth|65535u)) row[x] = depth|flat;
            }
        }
    }
}
#endif

#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline))
#endif
static void drawShade(const State& s, Work& work, const Tri& t, int top, int bottom) {
    const int from = max(int(t.y0), top), to = min(int(t.y2), bottom);
    const uint32_t down = uint32_t(from - t.y0);
    const int width = s.w, tx = t.x, y0 = t.y0, y1 = t.y1;
    const uint32_t slope0 = uint32_t(t.slope[0]), dz = uint32_t(t.dx[0]), dy0 = uint32_t(t.dy[0]);
    uint32_t long0 = uint32_t(t.edge[0]) + slope0 * down;
    uint32_t at0 = uint32_t(t.at[0]) + dy0 * down;
    int y = from;
    while (y < to) {
        const int part = y < y1 ? 1 : 2;
        const int stop = part == 1 ? min(to, y1) : to;
        const uint32_t slopeP = uint32_t(t.slope[part]);
        uint32_t side = uint32_t(t.edge[part]) + slopeP * uint32_t(y - (part == 1 ? y0 : y1));
        for (; y < stop; ++y, long0 += slope0, side += slopeP, at0 += dy0) {
            const int a = int(long0 + 0xffffu) >> 16, b = int(side + 0xffffu) >> 16;
            int x = max(min(a, b), 0);
            const int end = min(max(a, b), width);
            if (x >= end) continue;
            uint32_t* px = work.px[y - top];
            uint32_t z = at0 + dz * uint32_t(x - tx);
            for (; x < end; ++x, z += dz)
                if (z >> 14 >= px[x] >> 16) px[x] -= px[x] >> 2 & 0x39e7;
        }
    }
}

#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline))
#endif
static void drawSolid(const State& s, Work& work, const Batch& batch, unsigned index, int top, int bottom) {
    const Tri& t = batch.tri[index];
    const int from = max(int(t.y0), top), to = min(int(t.y2), bottom);
    const uint32_t down = uint32_t(from - t.y0);
    const int width = s.w, tx = t.x, y0 = t.y0, y1 = t.y1;
    const uint32_t slope0 = uint32_t(t.slope[0]);
    const uint32_t dz = uint32_t(t.dx[0]), dy0 = uint32_t(t.dy[0]);
    uint32_t long0 = uint32_t(t.edge[0]) + slope0 * down;
    uint32_t at0 = uint32_t(t.at[0]) + dy0 * down;
#ifdef C3D_FLAT_MATERIALS
    const uint32_t at1 = uint32_t(t.at[1]), at2 = uint32_t(t.at[2]), at3 = uint32_t(t.at[3]);
    constexpr uint32_t dr = 0, dg = 0, db = 0;
#else
    const uint32_t dy1 = uint32_t(t.dy[1]), dy2 = uint32_t(t.dy[2]), dy3 = uint32_t(t.dy[3]);
    const uint32_t dr = uint32_t(t.dx[1]), dg = uint32_t(t.dx[2]), db = uint32_t(t.dx[3]);
    uint32_t at1 = uint32_t(t.at[1]) + dy1 * down;
    uint32_t at2 = uint32_t(t.at[2]) + dy2 * down;
    uint32_t at3 = uint32_t(t.at[3]) + dy3 * down;
#endif
#ifdef C3D_DECALS
    const uint8_t slot = batch.receiver[index];
#endif
    int y = from;
    while (y < to) {
        const int part = y < y1 ? 1 : 2;
        const int stop = part == 1 ? min(to, y1) : to;
        const uint32_t slopeP = uint32_t(t.slope[part]);
        uint32_t side = uint32_t(t.edge[part]) + slopeP * uint32_t(y - (part == 1 ? y0 : y1));
        for (; y < stop; ++y, long0 += slope0, side += slopeP, at0 += dy0
#ifndef C3D_FLAT_MATERIALS
             , at1 += dy1, at2 += dy2, at3 += dy3
#endif
             ) {
            // Teto: o primeiro centro de pixel a direita da borda.
            const int a = int(long0 + 0xffffu) >> 16, b = int(side + 0xffffu) >> 16;
            int x = max(min(a, b), 0);
            const int end = min(max(a, b), width);
            if (x >= end) continue;
            uint32_t* px = work.px[y - top];
#ifdef C3D_DECALS
            auto* receiver = work.receiver[y - top];
#endif
            const uint32_t step = uint32_t(x - tx);
            uint32_t z = at0 + dz * step;
            uint32_t r = at1 + dr * step, g = at2 + dg * step, bl = at3 + db * step;
            const uint32_t* mix = kDither15[y & 3];
            // Uma faixa plana repete as quatro fases do dither. Preservar
            // o desempate de profundidade inclusive nas bordas coplanares.
            if (!(dz | dr | dg | db) && end-x >= 12) {
                const uint32_t depth = (z << 2) & 0xffff0000u;
                const uint32_t limit = depth | 65535u;
                uint32_t colors[4];
                for (int i = 0; i < 4; ++i) {
                    const uint32_t k = mix[(x+i) & 3];
                    colors[i] = depth | (r+k) >> 19 << 11 | (g+(k>>1)) >> 18 << 5 | (bl+k) >> 19;
                }
                for (; x+4 <= end; x += 4)
                    for (int i = 0; i < 4; ++i)
                        if (px[x+i] <= limit) {
                            px[x+i] = colors[i];
#ifdef C3D_DECALS
                            receiver[x+i] = slot;
#endif
                        }
            }
            for (; x < end; ++x, z += dz, r += dr, g += dg, bl += db) {
                // Compare the packed word, allowing any color at equal Z.
                const uint32_t depth = (z << 2) & 0xffff0000u;
                if (px[x] > (depth | 65535u)) continue;
#ifdef C3D_DECALS
                receiver[x] = slot;
#endif
                const uint32_t k = mix[x & 3];
                px[x] = depth | (r + k) >> 19 << 11 | (g + (k >> 1)) >> 18 << 5 | (bl + k) >> 19;
            }
        }
    }
}

static inline void draw(const State& s, Work& work, const Batch& batch, unsigned index, int top, int bottom) {
    const Tri& t = batch.tri[index];
    const uint32_t kind = t.kind;
#if defined(C3D_SWAY) && !defined(C3D_FLAT_MATERIALS)
    if (kind == Uniform) { drawUniform(t, work, top, bottom, s.w); return; }
#endif
    if (kind == Shade) { drawShade(s, work, t, top, bottom); return; }
#ifdef C3D_SHADERS
    if (kind >= ShaderKind) { drawShader(s, work, t, top, bottom); return; }
#endif
#if defined(C3D_TEXTURE_TRIS) && !defined(C3D_FLAT_MATERIALS)
    if (kind >= Mapped) { drawTexture(s, work, batch, index, top, bottom); return; }
#endif
    drawSolid(s, work, batch, index, top, bottom);
}

#ifdef C3D_PIXEL_SCALE
// Montar uma linha completa em SRAM rapida e despejar uma linha por vez na PSRAM
// evita alternar entre N linhas a cada 32-64 bytes no barramento.
template<int N>
#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline))
#endif
static void expandRow(const uint32_t* src, uint16_t* dst, int stride, int count, uint16_t* scratch = nullptr) {
    if ((reinterpret_cast<uintptr_t>(dst) & 3) || (stride & 1)) {
        for (int y = 0; y < N; ++y)
            for (int x = 0; x < count*N; ++x) dst[y*stride+x] = swap(uint16_t(src[x/N]));
        return;
    }
    using Pair = uint32_t __attribute__((may_alias));
    if (scratch) {
        auto* line = reinterpret_cast<Pair*>(scratch);
        auto* row0 = reinterpret_cast<Pair*>(dst);
        constexpr int rep = N / 2;
        const int words = count * rep;
        for (int x = 0; x < count; ++x) {
            const uint32_t sw = __builtin_bswap16(uint16_t(src[x]));
            const uint32_t pair = sw | (sw << 16);
            for (int k = 0; k < rep; ++k) {
                const int idx = x * rep + k;
                line[idx] = pair;
                row0[idx] = pair;
            }
        }
        for (int y = 1; y < N; ++y) {
            auto* row = reinterpret_cast<Pair*>(dst + y * stride);
            int w = 0;
            for (; w + 8 <= words; w += 8) {
                row[w+0] = line[w+0]; row[w+1] = line[w+1];
                row[w+2] = line[w+2]; row[w+3] = line[w+3];
                row[w+4] = line[w+4]; row[w+5] = line[w+5];
                row[w+6] = line[w+6]; row[w+7] = line[w+7];
            }
            for (; w < words; ++w) row[w] = line[w];
        }
        return;
    }
    Pair* rows[N];
    for (int y = 0; y < N; ++y) rows[y] = reinterpret_cast<Pair*>(dst + y*stride);
    constexpr int step = 8 * (N / 2);
    for (int x = 0; x < count; x += 8) {
        uint32_t p[8];
        for (int i = 0; i < 8; ++i) {
            const uint32_t sw = __builtin_bswap16(uint16_t(src[x+i]));
            p[i] = sw | (sw << 16);
        }
        for (int y = 0; y < N; ++y) {
            Pair* row = rows[y];
            rows[y] = row + step;
            for (int i = 0; i < 8; ++i)
                for (int k = 0; k < N/2; ++k) row[i*(N/2)+k] = p[i];
        }
    }
}

// Com 6x uma linha da S31 ocupa 1056 pixels antes do corte. A metade
// livre da faixa e os 16 words de guarda comportam essa linha inteira.
// Expandir uma vez e copiar trechos contiguos evita seis escritas
// intercaladas em PSRAM e a divisao por pixel nas bordas.
static inline void expandSixLine(const uint32_t* src, uint16_t* dst, int stride,
                                int begin, int end, int width, int trim,
                                uint32_t* line, [[maybe_unused]] bool vector) {
    const int left = max(0, begin*6-trim);
    const int right = min(width, end*6-trim);
    for (int i=begin; i<end; ++i) {
        const unsigned sw = swap(uint16_t(src[i]));
        const unsigned pair = sw | (sw<<16);
        line[3*i] = line[3*i+1] = line[3*i+2] = pair;
    }
    const auto* from = line + (left+trim)/2;
    const int words = (right-left)/2;
    for (int y=0; y<6; ++y) {
        auto* out = dst+y*stride+left;
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
        if (vector) {
            copy32(reinterpret_cast<const uint16_t*>(from),out,words/8);
            continue;
        }
#endif
        using Pair = uint32_t __attribute__((may_alias));
        auto* row = reinterpret_cast<Pair*>(out);
        for (int i=0; i<words; i+=8)
            for (int j=0; j<8; ++j) row[i+j] = from[i+j];
    }
}

#ifdef C3D_RETAIN_SIX
// Compare after grading. A moving HUD element also needs its old pixels
// restored, even on a flat sky. Coalesce only adjacent 8-pixel blocks.
static inline uint32_t retainSixLine(const uint32_t* src, uint16_t* dst, int stride,
                                 int begin, int end, uint32_t* prev, uint32_t force,
                                 uint32_t* line, bool vector) {
    int first=-1;
    uint32_t writes=0;
    force >>= begin/8;
    for (int x=begin; x<end; x+=8, force>>=1) {
        unsigned diff=force & 1;
        for (int j=x; j<x+8; j+=2) {
            unsigned rgb=uint16_t(src[j]) | (src[j+1]<<16);
            if (!diff) diff=rgb ^ prev[j/2];
            prev[j/2]=rgb;
        }
        if (diff) {
            writes |= 1u << (x/8);
            if (first<0) first=x;
        } else if (first>=0) {
            expandSixLine(src,dst,stride,first,x,1024,16,line,vector);
            first=-1;
        }
    }
    if (first>=0) expandSixLine(src,dst,stride,first,end,1024,16,line,vector);
    return writes;
}
#endif

// Os blocos extremos podem comecar ou terminar no meio de um pixel.
#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline))
#endif
static void expandSix(const uint32_t* src, uint16_t* dst, int stride, int begin, int end,
                      int width, int trim) {
    const auto edge = [&](int x) {
        const int left = max(0,x*6-trim), right = min(width,(x+8)*6-trim);
        for (int y = 0; y < 6; ++y) {
            uint16_t* row = dst+y*stride;
            for (int i = left; i < right; i += 2) {
                const uint16_t color = swap(uint16_t(src[(i+trim)/6]));
                row[i] = row[i+1] = color;
            }
        }
    };
    if (begin == 0 && trim) { edge(begin); begin += 8; }
    if (begin < end && end*6-trim > width) { end -= 8; edge(end); }
    if (begin < end) expandRow<6>(src+begin,dst+(begin*6-trim),stride,end-begin);
}
#endif

#ifdef C3D_LANTERN
#include "lantern_paint.inc"
#endif

static void paint(State& s, Work& work, int strip, [[maybe_unused]] bool vector, [[maybe_unused]] bool reuseTop = false) {
#ifdef C3D_WATER_PERSPECTIVE
    for (auto& line : work.scan) line.owner = -1;
#endif
#ifdef C3D_ATMOSPHERE
    if (s.weather.active && s.weather.flat) {
        int grade = s.weather.grade[s.slot][strip];
        if (work.grade != grade) lightTable(work,grade);
    }
#endif
    uint64_t mask = s.dirty[strip];
    const int tile = tileWidth(s);
    const int top = strip * kStrip, bottom = min(top + kStrip, s.h);
    const int pitch = s.view ? int(s.room->w) : s.w;
    const int offX = (pitch - s.w) / 2, offY = s.cropY;
    uint64_t initialize = mask;
    uint64_t lanternRows = 0;
#ifdef C3D_LANTERN
    // Sem malha no bloco, o fundo vai direto ao vidro e dispensa o z-buffer.
    if (s.view && s.lantern.on) {
        lanternRows = mask;
        const uint64_t bodies = s.batch[0].dirty[strip] | s.batch[1].dirty[strip];
        paintLantern<false>(s,work,mask & ~bodies,top,bottom);
        mask &= bodies;
        paintLantern<true>(s,work,mask,top,bottom);
        initialize = 0;
    }
#endif
#ifdef C3D_SWAY
    if (s.sway.mask && s.sway.follow < 0 && !s.layerWriting) initialize |= s.sway.dirty[strip];
    if (s.sway.mask && s.sway.follow >= 0 && s.sway.retained)
        initialize |= s.sway.prefix[0].dirty[strip] | s.sway.prefix[1].dirty[strip];
#endif
#ifdef C3D_OCEAN
    if (s.ocean.active) {
        auto& previous = s.ocean.highlights[s.slot][strip];
        const uint64_t geometry = s.batch[0].dirty[strip] | s.batch[1].dirty[strip];
        uint64_t needed = mask | previous | geometry;
#ifdef C3D_SWAY
        if (s.sway.mask) needed |= s.sway.dirty[strip];
#endif
#ifdef C3D_CONTACTS
        if (s.contacts) needed = ~0ull;
#endif
#ifdef C3D_DECALS
        if (s.decalCount) needed = ~0ull;
#endif
#ifdef C3D_HALOS
        if (s.haloCount) needed = ~0ull;
#endif
        const uint64_t highlights = paintOcean(s, work, strip, top, bottom, geometry, needed, reuseTop);
        mask |= previous | highlights;
        previous = highlights;
        initialize = 0;
    }
#endif
    for (uint64_t left = initialize; left;) {
        const int a = __builtin_ctzll(left);
        const uint64_t rest = ~(left >> a);
        const int n = rest ? __builtin_ctzll(rest) : 64;
        const int x0 = a * tile, x1 = min((a + n) * tile, s.w);
        for (int y = top; y < bottom; ++y) {
            uint32_t* px = work.px[y - top];
#ifdef C3D_STATIC_LAYER
            if (s.layerReady) {
                const uint32_t* from = s.layer + y*s.w;
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
                if (vector && !((uintptr_t(from+x0) | uintptr_t(px+x0) | (x1-x0)) & 15)) {
                    restore16(from+x0,px+x0,(x1-x0)/16);
                    continue;
                }
#endif
                for (int x = x0; x < x1; ++x) px[x] = from[x];
                continue;
            }
#endif
            if (s.view) {
                const uint8_t* from = s.index + (y + offY) * pitch + offX;
                const uint16_t* far = s.depth + (y + offY) * pitch + offX;
                for (int x = x0; x < x1; ++x) px[x] = uint32_t(far[x]) << 16 | plain(s)[from[x]];
            } else {
#ifdef C3D_DITHER_SKY
                const auto* row = s.sky[y];
                const uint32_t c0 = row[0], c1 = row[1], c2 = row[2], c3 = row[3];
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
                if (vector && !((uintptr_t(px+x0) | (x1-x0)) & 15)) {
                    fillPattern16(px+x0, c0, c1, c2, c3, (x1-x0)/16);
                    continue;
                }
#endif
                for (int x = x0; x < x1; x += 4) {
                    px[x] = c0; px[x+1] = c1; px[x+2] = c2; px[x+3] = c3;
                }
#else
                const uint32_t tone = s.sky[y];
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
                if (vector && !((uintptr_t(px+x0) | (x1-x0)) & 15)) {
                    fill16(px+x0, tone, (x1-x0)/16);
                    continue;
                }
#endif
                for (int x = x0; x < x1; ++x) px[x] = tone;
#endif
            }
        }
        left = a + n >= 64 ? 0 : left >> (a + n) << (a + n);
    }
#ifdef C3D_ATMOSPHERE
#ifdef C3D_STATIC_LAYER
    if (!s.layerWriting)
#endif
    if (s.weather.active) paintSurface(s.weather,work,strip);
#endif
#ifdef C3D_SWAY
    if (s.sway.mask && !s.layerWriting) {
        auto& field = s.sway;
        int painted = 0;
        if (field.follow >= 0) {
            // Plano horizontal, sem fundo em cache. Escrever antes dos atores.
            // O teste de profundidade deles preserva a oclusao pelo mar.
            for (int i = field.first[strip]; i < field.first[strip+1]; ++i) {
                const auto& run = field.spans[i];
                const int id = run.id & 32767;
                if (id >= field.limit) break;
                const int shift = field.shift[run.slot]-4;
                const int right = min(s.w,run.right+shift);
                int left = max(0,run.left+shift);
                painted += run.id >> 15;
                auto* row = work.px[run.row];
                const uint32_t value = run.depthColor;
                for (; left < right; ++left) row[left] = value;
            }
        } else if (field.sampled) {
            // O deslocamento inteiro nao altera a profundidade da amostra.
            int shift[32];
            for (int k = 0; k < field.slots; ++k) shift[k] = field.shift[field.slotMap[k]] - 4;
            const uint32_t limit = uint32_t(field.limit);
            const unsigned w = unsigned(s.w);
            for (int i=field.first[strip]; i<field.first[strip+1]; ++i) {
                const auto& f = field.samples.data[i];
                if ((f.rowId & 16383u) >= limit) break;
                painted += f.slotX>>15;
                const int x = (f.slotX & 1023) + shift[(f.slotX>>10)&31];
                if (unsigned(x) >= w) continue;
                auto& px = work.px[f.rowId>>14][x];
                if (px <= (f.depthColor|65535u)) px = f.depthColor;
            }
        } else if (field.linear) {
            for (int i=field.first[strip];i<field.first[strip+1];++i) {
                const auto& f = field.runs[i];
                if ((f.id & 32767) >= field.limit) break;
                painted += f.id>>15;
                const int offset = field.shift[f.start>>10]-4;
                const int start = (f.start&1023)+offset;
                const int end = min(s.w,(f.end&1023)+offset);
                uint32_t* line = work.px[f.end>>10];
                int x = max(0,start);
                uint32_t z = f.depth + f.step*uint32_t(x-start);
                const uint32_t step = f.step, color = f.color;
                for (;x<end;++x,z+=step) {
                    const uint32_t depth = (z<<2)&0xffff0000u;
                    if (line[x] <= (depth|65535u)) line[x]=depth|color;
                }
            }
        } else for (int i = field.first[strip]; i < field.first[strip+1]; ++i) {
            const unsigned id = field.refs[i];
            if (id >= unsigned(field.limit)) break;
            const auto& f = field.faces[id];
            const int offset = field.shift[f.slot];
            const int start = max(int(f.start),top), end = min(int(f.end),bottom);
            painted += start == f.start; // Uma vez por face mesmo cruzando faixas.
            for (int y = start; y < end; ++y) {
                const unsigned down = y-f.start;
                const int part = y < f.middle ? 1 : 2;
                const int a = int(f.edge[0]+f.slope[0]*down)>>16;
                const int b = int(f.edge[part]+f.slope[part]*down)>>16;
                int x = max(0,min(a,b)+offset);
                const int right = min(s.w,max(a,b)+offset);
                uint32_t z = f.z+f.dy*down+f.dx*uint32_t(x-offset);
                auto* row = work.px[y-top];
                for (; x < right; ++x,z+=f.dx) {
                    const uint32_t near = z>>14 & 65535;
                    if (near >= row[x]>>16) row[x] = near<<16 | f.color;
                }
            }
        }
        field.painted[strip] = painted;
    }
#endif
    for (uint32_t i = s.first[strip]; i < s.first[strip+1]; ++i)
        draw(s, work, s.batch[s.ref[i] >> 15], s.ref[i] & 0x7fff, top, bottom);
#ifdef C3D_CUBE_SKY
    // Only sample the sky in uncovered pixels of initialized tiles.
    if (!s.view && initialize) {
        for (int y=top; y<bottom; ++y) {
            auto* row=work.px[y-top];
            Vec start=s.fwd*s.zoom+s.up*(middleY(s)-y-.5f)+s.right*(.5f-.5f*s.w);
            for (uint64_t left=initialize; left; left&=left-1) {
                const int x0=__builtin_ctzll(left)*tile, end=min(x0+tile,s.w);
                for (int x=x0; x<end; ++x) if (!(row[x]>>16)) {
                    uint32_t c=cubeSky(godotAxes(start+s.right*float(x)));
                    if (s.fade!=256) {
                        unsigned k=s.fade;
                        c=((c&0xf81f)*k>>8&0xf81f) | ((c&0x7e0)*k>>8&0x7e0);
                    }
                    row[x]=c;
                }
            }
        }
    }
#endif
#ifdef C3D_CONTACTS
    shadeContacts(s, work, top, bottom);
#endif
#ifdef C3D_DECALS
    paintDecals(s, work, top, bottom);
#endif
#ifdef C3D_HALOS
    paintHalos(s,work,top,bottom);
#endif
#ifdef C3D_RETAIN_SIX
    const uint64_t restore = s.refreshHud ? ~0ull : s.overlay[s.slot][strip];
    // HUD damage is the union of requested invalidations and actual
    // writes to this buffer, not the bounds of all projected meshes.
    const bool compareSix=s.pixelScale==6 && s.w==176 && s.h==100 && s.trimX==16 &&
        s.screen->w==1024 && kMaxW+32>=176*6 &&
        !((uintptr_t(s.screen->px) | s.screen->stride*2) & 3);
    uint32_t written=0;
#endif
#ifdef C3D_RETAIN_HUD
#ifdef C3D_STATIC_LAYER
    if (!s.layerWriting)
#endif
    {
        mask &= ~s.cover[strip];
#ifdef C3D_PANEL_MASK
        mask &= ~C3D_PANEL_MASK(s,strip);
#endif
        s.dirty[strip] = mask | s.overlay[s.slot][strip];
        s.overlay[s.slot][strip] = 0;
    }
#endif
#ifdef C3D_ATMOSPHERE
    bool lit = false;
#ifdef C3D_STATIC_LAYER
    if (!s.layerWriting)
#endif
    if (s.weather.active) {
        lit = !s.weather.flat && s.weather.grade[s.slot][strip] &&
              !(s.screen->stride&1) && !(reinterpret_cast<uintptr_t>(s.screen->px)&3);
        illuminate(s,work,strip,lit ? mask & s.weather.mask[strip] : mask);
    }
#endif
    s.paintedMask[strip] = mask | lanternRows;
    for (uint64_t left = mask; left;) {
        const int a = __builtin_ctzll(left);
        const uint64_t rest = ~(left >> a);
        const int n = rest ? __builtin_ctzll(rest) : 64;
        const int x0 = a * tile, x1 = min((a + n) * tile, s.w);
        for (int y = top; y < bottom; ++y) {
            const uint32_t* from = work.px[y - top];
#ifdef C3D_STATIC_LAYER
            if (s.layerWriting) {
                uint32_t* to = s.layer + y*s.w;
                for (int x = x0; x < x1; ++x) to[x] = from[x];
                continue;
            }
#endif
#ifdef C3D_COLOR_GRADE
            gdGrade(s,work.px[y-top],x0,x1,y);
#endif
#ifdef C3D_OVERLAY_DEPTH
            for (int x = x0; x < x1; ++x) overlayZ[y*s.w+x] = from[x] >> 16;
#endif
#ifdef C3D_PIXEL_SCALE
            if (s.pixelScale > 1) {
                const int stride = s.screen->stride;
                auto* out = s.screen->px + stride*y*s.pixelScale;
#ifdef C3D_ATMOSPHERE
                if (lit) {
                    expandLit(work,from,out,stride,x0,x1,s.weather.mask[strip]);
                    continue;
                }
#endif
                if (s.pixelScale == 6) {
                    if (x1*6 <= kMaxW+32 && !((s.screen->w | s.trimX) & 15) &&
                        !((uintptr_t(out) | stride*2) & 3)) {
                        auto* scratch = work.px[y-top]+kMaxW/2;
#ifdef C3D_RETAIN_SIX
                        if (compareSix) {
                            written |= retainSixLine(from,out,stride,x0,x1,s.previousSix[s.slot][y],
                                          uint32_t(restore),scratch,vector);
                            continue;
                        }
#endif
                        expandSixLine(from,out,stride,x0,x1,s.screen->w,s.trimX,scratch,vector);
                        continue;
                    }
                    expandSix(from,out,stride,x0,x1,s.screen->w,s.trimX);
                    continue;
                }
                out += x0*s.pixelScale;
                // A segunda metade de work.px[y-top] fica livre quando pixelScale >= 2
                // (s.w <= kMaxW/2) e oferece 2*kMaxW bytes alinhados em 16 B na SRAM rapida.
                uint16_t* line = (x1 <= kMaxW / 2 && (x1 - x0) * s.pixelScale <= kMaxW)
                    ? reinterpret_cast<uint16_t*>(work.px[y - top] + (kMaxW / 2)) : nullptr;
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
                if (vector && line && s.pixelScale == 2) {
                    expandEight(from+x0,out,stride,(x1-x0)/8,line);
                    continue;
                }
                // A ampliacao 4x pede linhas alinhadas de 16 bytes.
                if (vector && line && s.pixelScale == 4 && !((uintptr_t(out) | stride*2) & 15)) {
                    expandFour(from+x0,out,stride,(x1-x0)/8,line);
                    continue;
                }
#endif
                if (s.pixelScale == 4) expandRow<4>(from+x0,out,stride,x1-x0,line);
                else if (s.pixelScale == 8) expandRow<8>(from+x0,out,stride,x1-x0,line);
                else expandRow<2>(from+x0,out,stride,x1-x0,line);
                continue;
            }
#endif
            uint16_t* to = s.screen->px + s.screen->stride * y;
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
            if (vector) {
                // Tanto os blocos sujos como a largura sao multiplos de 16.
                pack16(from+x0, to+x0, (x1-x0)/16);
                continue;
            }
#endif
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
#ifdef C3D_RETAIN_SIX
    if (compareSix) s.dirty[strip] = written | (s.dirty[strip] & restore);
#endif
}

static inline void resetStrips(State& s, int strips) {
#ifdef C3D_OCEAN
    if (s.ocean.active) { s.nextStrip = 0; return; }
#endif
    s.nextStrip = uint32_t(strips) << 16;
}

static inline int claimStrip(uint32_t& bounds, bool fromEnd) {
    uint32_t cur = __atomic_load_n(&bounds, __ATOMIC_RELAXED);
    for (;;) {
        const uint32_t lo = cur & 0xffffu, hi = cur >> 16;
        if (lo >= hi) return -1;
        const uint32_t next = fromEnd ? (lo | ((hi - 1u) << 16)) : ((lo + 1u) | (hi << 16));
        if (__atomic_compare_exchange_n(&bounds, &cur, next, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED))
            return fromEnd ? int(hi - 1u) : int(lo);
    }
}

struct Half { State* s; int first; Work* work; bool vector = false; };
static void paintHalf(void* arg) {
    auto& h = *static_cast<Half*>(arg);
#ifdef C3D_ATMOSPHERE
    h.work->grade = -1;
    h.work->lightFaces = h.s->weather.active && h.s->weather.flat;
#endif
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
    int scale=1;
#ifdef C3D_PIXEL_SCALE
    scale=h.s->pixelScale;
#endif
    h.vector = vectorReady(*h.s->screen,*h.work,scale);
#endif
#ifdef C3D_OCEAN
    if (h.s->ocean.active) {
        const int count = (h.s->h + kStrip - 1) / kStrip;
        int lastEnd = -1;
        for (;;) {
            const int i = int(__atomic_fetch_add(&h.s->nextStrip, uint32_t(kOceanGroup), __ATOMIC_RELAXED));
            if (i >= count) break;
            const int end = min(i + kOceanGroup, count);
            for (int j = i; j < end; ++j)
                paint(*h.s, *h.work, j, h.vector, j == i && i == lastEnd);
            lastEnd = end;
        }
        return;
    }
#endif
    // Roubo de duas pontas: hart 0 desce do topo e hart 1 (XespV) sobe da base,
    // mantendo localidade contigua na cache L1 e absorvendo mais faixas no hart 1.
    const bool fromEnd = h.first != 0;
    for (;;) {
        const int i = claimStrip(h.s->nextStrip, fromEnd);
        if (i < 0) break;
        uint64_t active = h.s->dirty[i];
#ifdef C3D_SWAY
        if (h.s->sway.mask && !h.s->layerWriting)
            active |= h.s->sway.dirty[i] | (h.s->first[i+1] - h.s->first[i]);
#endif
        if (active) paint(*h.s, *h.work, i, h.vector);
    }
}

static void tones(State& s) {
#ifdef C3D_LANTERN
    if (s.view && s.lantern.on) {
        Lantern& t = s.lantern;
        if (s.fadeDone != (s.fade | t.night << 9 | t.dim << 17)) {
            lanternTones(s);
            s.fadeDone = s.fade | t.night << 9 | t.dim << 17;
            s.valid = 0;
        }
    } else
#endif
    if (s.view && s.fadeDone != s.fade) {
        for (int i = 0; i < 256; ++i) {
            const uint32_t v = s.view->palette[i];
            const uint32_t r = (v >> 11) * uint32_t(s.fade) >> 8, g = (v >> 5 & 63) * uint32_t(s.fade) >> 8, b = (v & 31) * uint32_t(s.fade) >> 8;
            plain(s)[i] = uint16_t(r << 11 | g << 5 | b);
        }
        s.fadeDone = s.fade;
        s.valid = 0;
    }
    if (s.view) return;
#ifdef C3D_PROCEDURAL_SKY
    if (s.skyRamp) {
        // One centre ray per scanline. Lookup is quadratic in elevation to
        // keep the narrow ground transition smooth at low resolutions.
        for (int y = 0; y < s.h; ++y) {
            float v = (middleY(s) - y - .5f) / s.zoom;
            float height = (s.fwd.z + v*s.up.z) / root(1.f + v*v);
            float t = root(lower(1.f,size(height))) * 64;
            int index = min(63,toInt(t));
            const auto* row = s.skyRamp + (height < 0 ? 65 : 0) + index;
            int c[3];
            for (int i=0; i<3; ++i) {
                int shift=16-i*8;
                int a=(row[0]>>shift)&255, b=(row[1]>>shift)&255;
                c[i]=min(255,toInt((a+(b-a)*(t-index))*s.skyGain*s.fade/256.f+.5f));
            }
            for (int x=0; x<4; ++x) {
                int d=kDither[y&3][x]>>1;
                s.sky[y][x]=pack565(min(c[0]+d,255),min(c[1]+(d>>1),255),min(c[2]+d,255));
            }
        }
        return;
    }
#endif
    // A troca de tamanho, escala ou vista zera valid antes de tones().
    // Reusar inclusive o dither, mesmo que a saida exija pintura integral.
    int horizon = s.h, span = s.h;
#ifdef C3D_SKY_HORIZON
    // Deslizar o degrade para fora da tela em vez de comprimi-lo numa unica linha.
    if (!s.view) horizon = clamp(toInt(middleY(s)+s.zoom*s.fwd.z/max(s.up.z,0.001f)),0,s.h);
    span = max(horizon,(s.h+11)/12);
#endif
    const uint32_t key[4] = {s.skyTop, s.skyBottom, uint32_t(s.fade), uint32_t(horizon)};
    bool same = true;
    for (int i = 0; i < 4; ++i) { same &= key[i] == s.skyDone[i]; s.skyDone[i] = key[i]; }
    if (same && s.valid) return;
    s.valid = 0;
    for (int y = 0; y < s.h; ++y) {
        int c[3];
        for (int i = 0; i < 3; ++i) {
            const int a = int(s.skyTop >> (16 - 8*i) & 255), b = int(s.skyBottom >> (16 - 8*i) & 255);
            c[i] = (a + (b - a) * (span-horizon+min(y,horizon)) / span) * s.fade >> 8;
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
