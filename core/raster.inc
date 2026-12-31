#include "rgb565.inc"

// ---- Pintura
static const uint8_t kDither[4][4] = {{0,8,2,10},{12,4,14,6},{3,11,1,9},{15,7,13,5}};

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

static void draw(const State& s, Work& work, const Batch& batch, unsigned index, int top, int bottom) {
    const Tri& t = batch.tri[index];
#if defined(C3D_SWAY) && !defined(C3D_FLAT_MATERIALS)
    if (t.kind == Uniform) {
        drawUniform(t,work,top,bottom,s.w);
        return;
    }
#endif
    const int from = max(int(t.y0), top), to = min(int(t.y2), bottom);
    const uint32_t down = uint32_t(from - t.y0);
    uint32_t at[4], long0 = uint32_t(t.edge[0]) + uint32_t(t.slope[0]) * down;
#ifdef C3D_FLAT_MATERIALS
    for (int i = 1; i < 4; ++i) at[i] = uint32_t(t.at[i]);
    constexpr int fields = 1;
#else
    const int fields = t.kind == Shade ? 1 : 4;
#endif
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
#ifdef C3D_DECALS
            auto* receiver = work.receiver[y - top];
            const uint8_t slot = batch.receiver[index];
#endif
            const uint32_t step = uint32_t(x - t.x);
            uint32_t z = at[0] + dz * step;
            if (t.kind == Shade) {
                for (; x < end; ++x, z += dz) if (z >> 14 >= px[x] >> 16) px[x] -= px[x] >> 2 & 0x39e7;
#ifdef C3D_SHADERS
            } else if (t.kind >= ShaderKind) {
                shaderRow(s,t,px,at,y,x,end,work);
#endif
#if defined(C3D_TEXTURE_TRIS) && !defined(C3D_FLAT_MATERIALS)
            } else if (t.kind >= Mapped) {
                textureRow(s,batch.mapping[t.kind-Mapped],t,px,
                           at,y,x,end
#ifdef C3D_DECALS
                           ,receiver,slot
#endif
                           );
#endif
            } else {
#ifdef C3D_FLAT_MATERIALS
                constexpr uint32_t dr = 0, dg = 0, db = 0;
#else
                const uint32_t dr = uint32_t(t.dx[1]), dg = uint32_t(t.dx[2]), db = uint32_t(t.dx[3]);
#endif
                uint32_t r = at[1] + dr * step, g = at[2] + dg * step, bl = at[3] + db * step;
                const uint8_t* mix = kDither[y & 3];
                // Uma faixa plana repete as quatro fases do dither. Preservar
                // o desempate de profundidade inclusive nas bordas coplanares.
                if (!(dz | dr | dg | db) && end-x >= 12) {
                    const uint32_t depth = (z >> 14 & 0xffff) << 16;
                    uint32_t colors[4];
                    for (int i = 0; i < 4; ++i) {
                        const uint32_t k = uint32_t(mix[(x+i) & 3]) << 15;
                        colors[i] = depth | (r+k) >> 19 << 11 | (g+(k>>1)) >> 18 << 5 | (bl+k) >> 19;
                    }
                    for (; x+4 <= end; x += 4)
                        for (int i = 0; i < 4; ++i)
                            if (px[x+i] <= (depth | 65535u)) {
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
                    const uint32_t k = uint32_t(mix[x & 3]) << 15;
                    px[x] = depth | (r + k) >> 19 << 11 | (g + (k >> 1)) >> 18 << 5 | (bl + k) >> 19;
                }
            }
        }
        long0 += uint32_t(t.slope[0]);
        side += uint32_t(t.slope[part]);
        for (int i = 0; i < fields; ++i) at[i] += uint32_t(t.dy[i]);
    }
}

#ifdef C3D_PIXEL_SCALE
// Escrever diretamente no alvo, sem uma segunda leitura da PSRAM.
template<int N>
static void expandRow(const uint32_t* src, uint16_t* dst, int stride, int count) {
    if ((reinterpret_cast<uintptr_t>(dst) & 3) || (stride & 1)) {
        for (int y = 0; y < N; ++y)
            for (int x = 0; x < count*N; ++x) dst[y*stride+x] = swap(uint16_t(src[x/N]));
        return;
    }
    using Pair = uint32_t __attribute__((may_alias));
    for (int x = 0; x < count; x += 8) {
        uint32_t p[8];
        for (int i = 0; i < 8; ++i) {
            const uint32_t c = uint16_t(src[x+i]);
            const uint32_t sw = ((c & 0xffu) << 8) | (c >> 8);
            p[i] = sw | (sw << 16);
        }
        for (int y = 0; y < N; ++y) {
            auto* row = reinterpret_cast<Pair*>(dst + y*stride + x*N);
            for (int i = 0; i < 8; ++i)
                for (int k = 0; k < N/2; ++k) row[i*(N/2)+k] = p[i];
        }
    }
}

// Os blocos extremos podem comecar ou terminar no meio de um pixel.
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
                for (int x = x0; x < x1; ++x) px[x] = uint32_t(far[x]) << 16 | s.lut[from[x]];
            } else {
#ifdef C3D_DITHER_SKY
                const auto* row = s.sky[y];
                for (int x = x0; x < x1; x += 4) {
                    px[x] = row[0]; px[x+1] = row[1]; px[x+2] = row[2]; px[x+3] = row[3];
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
#ifdef C3D_RETAIN_HUD
#ifdef C3D_STATIC_LAYER
    if (!s.layerWriting)
#endif
    {
        mask &= ~s.cover[strip];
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
    s.paintedMask[strip] = mask;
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
                    expandSix(from,out,stride,x0,x1,s.screen->w,s.trimX);
                    continue;
                }
                out += x0*s.pixelScale;
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
                if (vector && s.pixelScale == 2) {
                    expandEight(from+x0,out,stride,(x1-x0)/8);
                    continue;
                }
                // A amplaicao 4x pede linhas alinhadas de 16 bytes. O 6x e o 8x
                // nao tem potencia de dois e ficam no caminho escalar.
                if (vector && s.pixelScale == 4 && !((uintptr_t(out) | stride*2) & 15)) {
                    expandFour(from+x0,out,stride,(x1-x0)/8);
                    continue;
                }
#endif
                if (s.pixelScale == 4) expandRow<4>(from+x0,out,stride,x1-x0);
                else if (s.pixelScale == 8) expandRow<8>(from+x0,out,stride,x1-x0);
                else expandRow<2>(from+x0,out,stride,x1-x0);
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
            const int i = __atomic_fetch_add(&h.s->nextStrip, kOceanGroup, __ATOMIC_RELAXED);
            if (i >= count) break;
            const int end = min(i + kOceanGroup, count);
            for (int j = i; j < end; ++j)
                paint(*h.s, *h.work, j, h.vector, j == i && i == lastEnd);
            lastEnd = end;
        }
        return;
    }
#endif
    // Divisao dinamica por roubo de faixas: o hart 1 (XespV) absorve mais
    // trabalho automaticamente e evita espera desbalanceada em joinFrame.
    const int count = (h.s->h + kStrip - 1) / kStrip;
    for (;;) {
        const int i = __atomic_fetch_add(&h.s->nextStrip, 1, __ATOMIC_RELAXED);
        if (i >= count) break;
        uint64_t active = h.s->dirty[i];
#ifdef C3D_SWAY
        if (h.s->sway.mask && !h.s->layerWriting)
            active |= h.s->sway.dirty[i] | (h.s->first[i+1] - h.s->first[i]);
#endif
        if (active) paint(*h.s, *h.work, i, h.vector);
    }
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
