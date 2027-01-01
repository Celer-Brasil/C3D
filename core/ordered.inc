// Cada tarefa escreve uma faixa disjunta, na ordem do pintor. O inicio
// e o fim da linha podem estar desalinhados, mesmo num painel alinhado.

static inline int min(int a, int b) { return a < b ? a : b; }
static inline int max(int a, int b) { return a > b ? a : b; }
static inline uint16_t swap565(uint16_t v) { return uint16_t(v << 8 | v >> 8); }
static inline unsigned hart() {
#ifdef __riscv
    unsigned id;
    asm volatile("csrr %0, mhartid" : "=r"(id));
    return id;
#else
    return 0;
#endif
}

static inline unsigned ticks() {
#ifdef __riscv
    return c3d::cycles();
#else
    // O host varia o tempo para exercitar a divisao movel das faixas.
    static unsigned n, seed;
    seed = seed * 1103515245u + 12345u;
    return n += seed >> 16;
#endif
}

// Primitiva ja projetada. Triangulo: vertices em ordem de Y e inclinacoes
// das arestas 0-2, 0-1 e 1-2. Retangulo e disco: Y em [y0,y1).
struct Prim {
    enum Kind : uint8_t { Triangle, Rect, Disc, Ribbon, Cached };
    struct Run { int16_t x; uint16_t color; };
    struct Line { const Run* start; unsigned count; };
    struct Column { int16_t upper, lower; uint16_t a, b; };
    union {
        int32_t slope[3];
        const Line* lines;
        struct { const Column* row; int16_t count, dx; } mesh;
    };
    int16_t x[3], y[3];
    uint16_t color;
    Kind kind;
};
static_assert(sizeof(Prim) == (sizeof(void*) == 4 ? 28 : 32));

// Metade da cena, projetada uma vez na ordem do pintor. Cada faixa de 8 linhas
// recebe os indices do que a toca, e os nucleos pintam faixa por faixa com
// as listas de linhas dentro da cache.
struct Geometry {
    static constexpr int maxPrims = 2048, maxRefs = 6500, strip = 12, strips = (maxHeight+strip-1)/strip;
    // Malha de faixas horizontais. Cada par de colunas define dois
    // triangulos com cores independentes e uma diagonal compartilhada.
    using Column = Prim::Column;
    static constexpr unsigned maxColumns = 1408;
    Column columns[maxColumns];
    unsigned used;
    Prim prims[maxPrims];
    // Indice em cima, primeira e ultima palavra de 32 pixels embaixo. O
    // descarte por oclusao nao precisa buscar a primitiva na PSRAM.
    uint32_t refs[maxRefs];
    // (s0<<24)|(s1<<16)|(w0<<8)|w1: finish() distribui sem reler prims[].
    uint32_t meta[maxPrims];
    uint16_t first[strips+1];
    int width, height;
    unsigned count, triangles;
    bool dropped;


    void begin(int w, int h) {
        width = w; height = h;
        used = count = triangles = 0;
        dropped = false;
        for (auto& n : first) n = 0;
    }
    Prim* add(Prim::Kind kind, int top, int bottom, int left, int right, uint16_t color) {
        if (count == maxPrims) { dropped = true; return nullptr; }
        const unsigned s0 = unsigned(max(top, 0)) / strip;
        const unsigned s1 = unsigned(min(bottom, height) - 1) / strip;
        for (unsigned s = s0; s <= s1; ++s) ++first[s];
        const unsigned w0 = unsigned(max(left, 0)) >> 5;
        const unsigned w1 = unsigned(min(right, width - 1)) >> 5;
        meta[count] = (s0 << 24) | (s1 << 16) | (w0 << 8) | w1;
        Prim& p = prims[count++];
        p.kind = kind;
        p.color = color;
        return &p;
    }
    __attribute__((noinline)) void rect(int x, int y, int w, int h, uint16_t c) {
        if (w <= 0 || h <= 0 || x >= width || x + w <= 0 || y >= height || y + h <= 0) return;
        if (Prim* p = add(Prim::Rect,y,y+h,x,x+w-1,c)) {
            p->x[0] = int16_t(x); p->x[1] = int16_t(x+w);
            p->y[0] = int16_t(y); p->y[1] = int16_t(y+h);
        }
    }
    void disc(int x, int y, int r, uint16_t c) {
        if (r < 0 || x + r < 0 || x - r >= width || y + r < 0 || y - r >= height) return;
        if (Prim* p = add(Prim::Disc,y-r,y+r+1,x-r,x+r,c)) {
            p->x[0] = int16_t(x); p->x[1] = int16_t(r);
            p->y[0] = int16_t(y-r); p->y[1] = int16_t(y+r+1);
        }
    }
    static void order(Point& a, Point& b) {
        if (a.y > b.y) { Point t = a; a = b; b = t; }
    }
    static inline int32_t edgeSlope(int dx, int dy) {
        if (!dx) return 0;
        if (dy == 1) return dx * 65536;
        if (dy <= 64) {
            static constexpr uint32_t inv[65] = {
                0x00000000u, 0x00000000u, 0x80000000u, 0xaaaaaaabu, 0x80000000u, 0xcccccccdu, 0xaaaaaaabu, 0x92492493u,
                0x80000000u, 0xe38e38e4u, 0xcccccccdu, 0xba2e8ba3u, 0xaaaaaaabu, 0x9d89d89eu, 0x92492493u, 0x88888889u,
                0x80000000u, 0xf0f0f0f1u, 0xe38e38e4u, 0xd79435e6u, 0xcccccccdu, 0xc30c30c4u, 0xba2e8ba3u, 0xb21642c9u,
                0xaaaaaaabu, 0xa3d70a3eu, 0x9d89d89eu, 0x97b425eeu, 0x92492493u, 0x8d3dcb09u, 0x88888889u, 0x84210843u,
                0x80000000u, 0xf83e0f84u, 0xf0f0f0f1u, 0xea0ea0ebu, 0xe38e38e4u, 0xdd67c8a7u, 0xd79435e6u, 0xd20d20d3u,
                0xcccccccdu, 0xc7ce0c7du, 0xc30c30c4u, 0xbe82fa0cu, 0xba2e8ba3u, 0xb60b60b7u, 0xb21642c9u, 0xae4c415du,
                0xaaaaaaabu, 0xa72f053au, 0xa3d70a3eu, 0xa0a0a0a1u, 0x9d89d89eu, 0x9a90e7dau, 0x97b425eeu, 0x94f20950u,
                0x92492493u, 0x8fb823efu, 0x8d3dcb09u, 0x8ad8f2fcu, 0x88888889u, 0x864b8a7eu, 0x84210843u, 0x82082083u,
                0x80000000u,
            };
            const uint32_t ax = uint32_t(dx < 0 ? -dx : dx);
            const unsigned s = 31u - unsigned(__builtin_clz(unsigned(dy - 1)));
            const uint32_t q = uint32_t((uint64_t(ax << 16) * inv[dy]) >> (32u + s));
            return dx < 0 ? -int32_t(q) : int32_t(q);
        }
        return (dx * 65536) / dy;
    }
    // Vertices ate +-16000: a diferenca em Q16.16 cabe em 32 bits.
    __attribute__((noinline)) void tri(Point a, Point b, Point c, uint16_t color) {
        order(a, b); order(b, c); order(a, b);
        if (a.y >= height || c.y <= 0 || a.y == c.y) return;
        const int left = min(a.x, min(b.x, c.x)), right = max(a.x, max(b.x, c.x));
        if (left >= width || right < 0 ||
            (b.x-a.x)*(c.y-a.y) == (c.x-a.x)*(b.y-a.y)) return;
        Prim* p = add(Prim::Triangle,a.y,c.y,left,right,color);
        if (!p) return;
        ++triangles;
        p->x[0] = int16_t(a.x); p->y[0] = int16_t(a.y);
        p->x[1] = int16_t(b.x); p->y[1] = int16_t(b.y);
        p->x[2] = int16_t(c.x); p->y[2] = int16_t(c.y);
        p->slope[0] = edgeSlope(c.x - a.x, c.y - a.y);
        p->slope[1] = a.y == b.y ? 0 : edgeSlope(b.x - a.x, b.y - a.y);
        p->slope[2] = b.y == c.y ? 0 : edgeSlope(c.x - b.x, c.y - b.y);
    }
    void quad(Point a, Point b, Point c, Point d, uint16_t color) {
        tri(a, b, c, color); tri(a, c, d, color);
    }
    // Malha indexada em ordem do pintor. A matriz transforma coordenadas
    // locais em coordenadas da camera (+Y para frente, +Z para cima).
    template<size_t V, size_t F>
    void mesh(const Camera& camera, const Mat& transform, const int8_t (&vertices)[V][3],
              const uint16_t (&faces)[F][4], Point (&out)[V]) {
        for (size_t i = 0; i < V; ++i) {
            const auto& a = vertices[i];
            out[i] = camera.project(place(transform,{float(a[0]),float(a[1]),float(a[2])}));
        }
        for (auto& f : faces) tri(out[f[0]],out[f[1]],out[f[2]],f[3]);
    }
    // As duas linhas chegam em X crescente. Uma coluna sentinela fecha a malha.
    template<size_t N>
    void ribbon(int y0, int y1, const Column (&row)[N]) {
        submitRibbon<true>(y0,y1,row,0);
    }
    // Faixa rigida com translacao horizontal. As colunas devem permanecer
    // validas e imutaveis ate o fim de render(), inclusive na outra tarefa.
    template<size_t N>
    void ribbonRef(int y0, int y1, const Column (&row)[N], int dx) {
        submitRibbon<false>(y0,y1,row,dx);
    }
    // Malha rigida reutilizada em muitos quadros. Finalizar depois de
    // editar as colunas. Uma faixa recortada volta a contar face a face.
    template<size_t N>
    struct PreparedRibbon {
        Column row[N]{};
        void prepare() {
            faces = 0;
            for (size_t i = 1; i < N; ++i)
                faces += (row[i-1].upper < row[i].upper) + (row[i-1].lower < row[i].lower);
        }
    private:
        friend struct Geometry;
        int faces = 0;
    };
    template<size_t N>
    void ribbonRef(int y0, int y1, const PreparedRibbon<N>& strip, int dx) {
        submitRibbon<false>(y0,y1,strip.row,dx,strip.faces);
    }
private:
    template<bool CopyRow, size_t N>
    void submitRibbon(int y0, int y1, const Column (&row)[N], int dx, int cached = -1) {
        static_assert(N > 1 && N <= maxColumns);
        if (y0 >= height || y1 <= 0 || y1 <= y0) return;
        const int l = min(row[0].upper,row[0].lower) + dx, r = max(row[N-1].upper,row[N-1].lower) + dx;
        if (l >= width || r <= 0 || l >= r) return;
        if ((CopyRow && used + N > maxColumns) || dx < -32768 || dx > 32767) { dropped = true; return; }
        const int x0 = max(l, 0), x1 = min(r, width);
        auto* p = add(Prim::Ribbon,y0,y1,x0,x1-1,row[0].a);
        if (!p) return;
        p->x[0] = int16_t(x0); p->x[1] = int16_t(x1);
        p->y[0] = int16_t(y0); p->y[1] = int16_t(y1);
        p->mesh = {CopyRow ? columns + used : row, int16_t(N-1), int16_t(dx)};
        if (!CopyRow && cached > 0 && l >= 0 && r <= width) {
            triangles += cached;
            return;
        }
        for (unsigned i = 0; i < N-1; ++i) {
            const auto a = row[i], b = row[i+1];
            if (min(a.upper,a.lower) < width-dx && max(b.upper,b.lower) > -dx) {
                triangles += (a.upper < b.upper) + (a.lower < b.lower);
            }
            if (CopyRow) columns[used++] = a;
        }
        if (CopyRow) columns[used++] = row[N-1];
    }
public:
    // Ordenacao por contagem: soma os totais e distribui de tras para a
    // frente. Cada faixa conserva a ordem do pintor sem reler prims[].
    void finish() {
        unsigned total = 0;
        for (auto& n : first) { total += n; n = uint16_t(min(int(total),maxRefs)); }
        if (total > unsigned(maxRefs)) { dropped = true; return; }
        for (unsigned i = count; i--;) {
            const uint32_t m = meta[i];
            const unsigned s0 = m >> 24, s1 = (m >> 16) & 255u;
            const uint32_t ref = (i << 16) | (m & 0xffffu);
            for (unsigned s = s0; s <= s1; ++s)
                if (first[s]) refs[--first[s]] = ref;
        }
    }
};

struct Raster {
    CelerScreen* screen;
    int top, bottom;
    bool vector;
    unsigned vectors = 0;

    // Resultado de cada linha: trechos visiveis em ordem de X, sem
    // sobreposicao. A palavra leva o inicio em cima e a cor embaixo. O fim e
    // o inicio do trecho seguinte. A cor 0 fica reservada a "sem pixel".
    // 896 bytes por linha. Mesmo com as duas paginas e as duas faixas
    // de trabalho, o historico cabe no espaco da copia DMA de 1024x464.
    static constexpr unsigned maxSpans = 222;
    struct Row { uint16_t overflow, count; uint32_t spans[maxSpans+1]; };
    Row* rows = nullptr;   // o que este buffer do painel mostra agora
    bool retained = false; // rows vale como referencia para o delta

    // Linha em construcao, pintada da frente para tras. cover marca pixels
    // ja resolvidos: o que esta escondido morre num teste de bits. edge marca
    // o inicio de cada trecho novo e color[] guarda a cor a partir dali.
    // RGB565 direto: as duas faixas cabem na SRAM e dispensam uma
    // busca por cor e o limite de 256 tons da paleta compartilhada.
    struct Work { uint32_t cover[32], edge[32]; uint16_t color[1024]; };
    Work* work = nullptr;
    void begin(int y) {
        auto& line = work[y - top];
        const unsigned words = unsigned(screen->w) >> 5;
        for (unsigned i = 0; i < words; ++i) line.cover[i] = line.edge[i] = 0;
    }
    __attribute__((noinline)) static void insert(Work& line, unsigned x, unsigned end, uint16_t color) {
        unsigned k = x >> 5;
        const unsigned last = (end - 1) >> 5;
        uint32_t mask = ~0u << (x & 31);
        if (k == last) {
            mask &= ~0u >> (31 - ((end - 1) & 31));
            const uint32_t cov = line.cover[k];
            if (cov == ~0u) return;
            const uint32_t fresh = mask & ~cov;
            if (!fresh) return;
            uint32_t starts = fresh & ~(fresh << 1);
            line.cover[k] = cov | fresh;
            line.edge[k] |= starts;
            uint16_t* tone = line.color + (k << 5);
            do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
            return;
        }
        uint32_t carry = 0;
        {
            const uint32_t cov = line.cover[k];
            if (cov != ~0u) {
                const uint32_t fresh = mask & ~cov;
                if (fresh) {
                    uint32_t starts = fresh & ~(fresh << 1);
                    line.cover[k] = cov | fresh;
                    line.edge[k] |= starts;
                    uint16_t* tone = line.color + (k << 5);
                    do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
                    carry = fresh >> 31;
                }
            }
        }
        for (++k; k < last; ++k) {
            const uint32_t cov = line.cover[k];
            if (cov == ~0u) { carry = 0; continue; }
            if (!cov) {
                line.cover[k] = ~0u;
                if (!carry) {
                    line.edge[k] |= 1u;
                    line.color[k << 5] = color;
                }
                carry = 1;
                continue;
            }
            const uint32_t fresh = ~cov;
            uint32_t starts = fresh & ~(fresh << 1 | carry);
            line.cover[k] = ~0u;
            if (starts) {
                line.edge[k] |= starts;
                uint16_t* tone = line.color + (k << 5);
                do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
            }
            carry = fresh >> 31;
        }
        const uint32_t cov = line.cover[last];
        if (cov == ~0u) return;
        const uint32_t endMask = ~0u >> (31 - ((end - 1) & 31));
        const uint32_t fresh = endMask & ~cov;
        if (fresh) {
            uint32_t starts = fresh & ~(fresh << 1 | carry);
            line.cover[last] = cov | fresh;
            if (starts) {
                line.edge[last] |= starts;
                uint16_t* tone = line.color + (last << 5);
                do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
            }
        }
    }
    // Oclusao da faixa: colunas ja cobertas em todas as linhas. So as
    // palavras tocadas por uma primitiva alta sao refeitas, entao o mapa
    // pode atrasar e deixar desenhar a mais, nunca a menos.
    uint32_t closed = 0; // Um bit por grupo de 32 pixels.
    void drawFront(const Prim* prims, const uint32_t* refs, unsigned count) {
        const int height = bottom - top;
        const int width = screen->w;
        const uint32_t fullMask = ~0u >> (32 - (unsigned(width) >> 5));
        if (closed == fullMask) return;
        while (count--) {
            const uint32_t ref = refs[count];
            const unsigned from = ref >> 8 & 255, last = ref & 255;
            uint32_t open = (~0u << from) & (~0u >> (31-last)) & ~closed;
            if (!open) continue;
            const unsigned loW = unsigned(__builtin_ctz(open));
            const unsigned hiW = 31u - unsigned(__builtin_clz(open));
            const int clipLo = int(loW << 5);
            const int clipHi = min(width, int((hiW + 1u) << 5));
            const Prim& p = prims[ref >> 16];
            if (p.kind == Prim::Triangle) {
                if (loW == hiW) drawTriWord(p, loW, clipLo, clipHi - 1);
                else drawTriFront(p, clipLo, clipHi - 1);
            } else if (p.kind == Prim::Ribbon) ribbonFront(p, clipLo, clipHi);
            else if (p.kind == Prim::Rect) drawRectFront(p, clipLo, clipHi);
            else if (p.kind == Prim::Cached) cachedClip(p, clipLo, clipHi);
            else draw(p);
            const int y0 = p.y[0], y1 = p.kind == Prim::Triangle ? p.y[2] : p.y[1];
            if (min(y1,bottom) - max(y0,top) < 5) continue;
            open &= ~closed;
            for (; open; open &= open-1) {
                const unsigned k = __builtin_ctz(open);
                if (work[0].cover[k] != ~0u || work[height - 1].cover[k] != ~0u) continue;
                int i = 1;
                while (i < height - 1 && work[i].cover[k] == ~0u) ++i;
                if (i >= height - 1) closed |= 1u << k;
            }
            if (closed == fullMask) return;
        }
    }
    // Le os bits em ordem de X e junta vizinhos da mesma cor. Devolve o
    // numero de trechos, ou zero se a linha passar do limite.
    unsigned pack(const Work& line, uint32_t* now) const {
        const unsigned words = unsigned(screen->w) >> 5;
        uint32_t* out = now;
        uint32_t* const limit = now + maxSpans;
        const uint16_t* col = line.color;
        const uint32_t* edge = line.edge;
        uint32_t color = ~0u;
        unsigned base = 0;
        for (unsigned k = 0; k < words; ++k, col += 32, base += 0x200000u) {
            uint32_t bits = edge[k];
            while (bits) {
                const unsigned b = __builtin_ctz(bits);
                bits &= bits - 1;
                const uint32_t tone = col[b];
                if (tone == color) continue;
                if (out == limit) return 0;
                color = tone;
                *out++ = base | (b << 16) | tone;
            }
        }
        *out = unsigned(screen->w) << 16;
        return unsigned(out - now);
    }
    inline void emitRow(uint16_t* dstRow, unsigned x, unsigned end, uint16_t color) {
        unsigned n = end - x;
        const uint16_t raw = swap565(color);
        uint16_t* dst = dstRow + x;
        if (n >= 8) { fillRaw(dst, int(n), raw); return; }
        if (n >= 4) {
            if (uintptr_t(dst) & 2) { *dst++ = raw; --n; }
            using Pair = uint32_t __attribute__((may_alias));
            const uint32_t two = raw * 0x10001u;
            auto* p = reinterpret_cast<Pair*>(dst);
            do { *p++ = two; n -= 2; } while (n >= 2);
            if (n) *reinterpret_cast<uint16_t*>(p) = raw;
            return;
        }
        dst[0] = raw;
        if (n > 1) {
            dst[1] = raw;
            if (n > 2) dst[2] = raw;
        }
    }
    // Escreve so os pixels cuja cor mudou desde a ultima vez neste buffer e
    // atualiza o historico no lugar, tambem so onde mudou.
    void flush(int y) {
        auto& line = work[y - top];
        const unsigned width = screen->w;
        const unsigned words = width >> 5;
        const uint32_t fullMask = ~0u >> (32 - words);
        // O que ninguem cobriu fica sem pixel (a agua do PPA, por exemplo).
        if ((closed & fullMask) != fullMask) {
            uint32_t full = ~0u;
            for (unsigned k = 0; k < words; ++k) full &= line.cover[k];
            if (~full) insert(line,0,width,0);
        }
        uint32_t now[maxSpans+1];
        const unsigned count = pack(line,now);
        auto& row = rows[y];
        uint16_t* const dstRow = screen->px + screen->stride * y;
        if (!count) {
            // Acima do limite: escrever inteira e nao guardar historico.
            row.overflow = 1;
            row.count = 0;
            unsigned start = 0;
            for (unsigned x = 1; x <= width; ++x)
                if (x == width || (line.edge[x >> 5] >> (x & 31) & 1)) {
                    const uint16_t c = line.color[start];
                    if (c) emitRow(dstRow,start,x,c);
                    start = x;
                }
            return;
        }
        unsigned changed = 0;
        if (retained && !row.overflow) {
            while (changed <= count && row.spans[changed] == now[changed]) ++changed;
            if (changed > count) return;
            // O ultimo trecho igual ainda pode terminar em outro pixel.
            const unsigned from = changed ? changed-1 : 0;
            delta(dstRow, now+from, row.spans+from, width);
        } else {
            for (unsigned i = 0; i < count; ++i) {
                const uint16_t c = uint16_t(now[i]);
                if (c) emitRow(dstRow, now[i] >> 16, now[i+1] >> 16, c);
            }
        }
        row.overflow = 0;
        row.count = uint16_t(count);
        for (unsigned i = changed; i <= count; ++i) row.spans[i] = now[i];
    }
    void delta(uint16_t* dstRow, const uint32_t* a, const uint32_t* b, unsigned stopX) {
        uint32_t va = *a, vb = *b;
        uint32_t na = a[1], nb = b[1];
        unsigned x = va >> 16, start = x;
        uint16_t pending = 0;
        for (;;) {
            if (!pending) {
                while (va == vb && na == nb) {
                    x = na >> 16;
                    if (x >= stopX) return;
                    ++a; ++b;
                    va = na; vb = nb;
                    na = a[1]; nb = b[1];
                }
            }
            const unsigned ea = na >> 16, eb = nb >> 16;
            const uint16_t ca = uint16_t(va);
            const uint16_t color = ca == uint16_t(vb) ? 0 : ca;
            if (color != pending) {
                if (pending) emitRow(dstRow, start, x, pending);
                start = x;
                pending = color;
            }
            x = ea < eb ? ea : eb;
            if (x >= stopX) break;
            if (ea == x) { ++a; va = na; na = a[1]; }
            if (eb == x) { ++b; vb = nb; nb = b[1]; }
        }
        if (pending) emitRow(dstRow, start, stopX, pending);
    }
    // Fim inclusivo. 1 palavra inline para caminhos secundarios.
    static inline void shortSpan(Work& line, unsigned x0, unsigned x1, uint16_t color) {
        const unsigned k = unsigned(x0) >> 5;
        if (k != (unsigned(x1) >> 5)) {
            insert(line, x0, x1 + 1, color);
            return;
        }
        const uint32_t cover = line.cover[k];
        if (cover == ~0u) return;
        const uint32_t fresh = (~0u << (x0 & 31)) & (~0u >> (31 - (x1 & 31))) & ~cover;
        if (!fresh) return;
        uint32_t starts = fresh & ~(fresh << 1);
        line.cover[k] = cover | fresh;
        line.edge[k] |= starts;
        uint16_t* tone = line.color + (k << 5);
        do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
    }
    // 1 e 2 palavras inline (94% das linhas de triangulo sem chamada externa).
    static inline void shortSpan2(Work& line, unsigned x0, unsigned x1, uint16_t color) {
        const unsigned k = unsigned(x0) >> 5;
        const unsigned k1 = unsigned(x1) >> 5;
        if (k == k1) {
            const uint32_t cover = line.cover[k];
            if (cover == ~0u) return;
            const uint32_t fresh = (~0u << (x0 & 31)) & (~0u >> (31 - (x1 & 31))) & ~cover;
            if (!fresh) return;
            uint32_t starts = fresh & ~(fresh << 1);
            line.cover[k] = cover | fresh;
            line.edge[k] |= starts;
            uint16_t* tone = line.color + (k << 5);
            do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
            return;
        }
        if (k + 1 == k1) {
            uint32_t carry = 0;
            const uint32_t c0 = line.cover[k];
            if (c0 != ~0u) {
                const uint32_t fresh0 = (~0u << (x0 & 31)) & ~c0;
                if (fresh0) {
                    uint32_t starts = fresh0 & ~(fresh0 << 1);
                    line.cover[k] = c0 | fresh0;
                    line.edge[k] |= starts;
                    uint16_t* tone = line.color + (k << 5);
                    do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
                    carry = fresh0 >> 31;
                }
            }
            const uint32_t c1 = line.cover[k1];
            if (c1 == ~0u) return;
            const uint32_t fresh1 = (~0u >> (31 - (x1 & 31))) & ~c1;
            if (!fresh1) return;
            uint32_t starts = fresh1 & ~(fresh1 << 1 | carry);
            line.cover[k1] = c1 | fresh1;
            if (starts) {
                line.edge[k1] |= starts;
                uint16_t* tone = line.color + (k1 << 5);
                do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
            }
            return;
        }
        insert(line,x0,x1+1,color);
    }
    void span(int y, int x, int end, uint16_t color) {
        if (!rows) { fill(y,x,end,color); return; }
        x = max(x,0);
        end = min(end,screen->w);
        if (end <= x) return;
        shortSpan(work[y - top],x,end-1,color);
    }
    __attribute__((noinline)) void fillRaw(uint16_t* dst, int n, uint16_t raw) {
#if defined(__riscv_xespv)
        if (vector && (n >= 15 || (n >= 8 && !(uintptr_t(dst) & 15)))) {
            alignas(16) const uint16_t value = raw;
            while (uintptr_t(dst) & 15) { *dst++ = raw; --n; }
            // XespV: broadcast de um RGB565 e oito pixels por store.
            // a0 e a1 sao registradores aceitos pelas instrucoes PIE.
            register uint16_t* out asm("a0") = dst;
            register const uint16_t* in asm("a1") = &value;
            unsigned blocks = unsigned(n) >> 3;
            vectors += blocks;
            asm volatile(
                "esp.vldbc.16.ip q0, %1, 0\n"
#if defined(__riscv_xesploop)
                // Cada volta longa cobre 64 pixels. Inicio/fim alinhados,
                // oito stores de 32 bits de instrucao e fim inteiro (IDF HWLP).
                "srli t0, %2, 3\n"
                "beqz t0, 2f\n"
                ".balign 4\n"
                ".option push\n"
                ".option norvc\n"
                "esp.lp.setup 0, t0, 3f\n"
                ".rept 8\n"
                "esp.vst.128.ip q0, %0, 16\n"
                ".endr\n"
                "3: addi %2, %2, -8\n"
                ".option pop\n"
                "beqz %2, 4f\n"
                "2:\n"
#endif
                "1: esp.vst.128.ip q0, %0, 16\n"
                "addi %2, %2, -1\n"
                "bnez %2, 1b\n"
                "4:\n"
                : "+&r"(out), "+&r"(in), "+&r"(blocks) : : "t0", "memory");
            dst = out;
            n &= 7;
        }
#endif
        if ((uintptr_t(dst) & 2) && n) { *dst++ = raw; --n; }
        using Pair = uint32_t __attribute__((may_alias));
        const uint32_t two = raw * 0x10001u;
        auto* p = reinterpret_cast<Pair*>(dst);
        while (n >= 8) {
            p[0] = two; p[1] = two; p[2] = two; p[3] = two;
            p += 4;
            n -= 8;
        }
        while (n >= 2) {
            *p++ = two;
            n -= 2;
        }
        if (n) *reinterpret_cast<uint16_t*>(p) = raw;
    }
    void fill(int y, int x, int end, uint16_t color) {
        x = max(0, x);
        int n = min(screen->w, end) - x;
        if (n <= 0) return;
        fillRaw(screen->px + screen->stride * y + x, n, swap565(color));
    }
    // 0 = totalmente coberto, 1 = totalmente livre (reservado), 2 = parcial
    static int classify(Work& line, unsigned x, unsigned end) {
        const unsigned first = x >> 5, last = (end - 1) >> 5;
        const uint32_t left = ~0u << (x & 31), right = ~0u >> (31 - ((end - 1) & 31));
        if (first == last) {
            const uint32_t m = left & right, c = line.cover[first];
            if ((c & m) == m) return 0;
            if (!(c & m)) { line.cover[first] = c | m; return 1; }
            return 2;
        }
        uint32_t any = (line.cover[first] & left) | (line.cover[last] & right);
        uint32_t all = (line.cover[first] | ~left) & (line.cover[last] | ~right);
        for (unsigned k = first + 1; k < last; ++k) {
            const uint32_t c = line.cover[k];
            any |= c;
            all &= c;
            if (any && ~all) return 2;
        }
        if (!~all) return 0;
        if (!any) {
            line.cover[first] |= left;
            line.cover[last] |= right;
            for (unsigned k = first + 1; k < last; ++k) line.cover[k] = ~0u;
            return 1;
        }
        return 2;
    }
    static inline int ribbonStep(int dy) {
        static constexpr uint16_t table[33] = {
            0, 0, 32768, 21845, 16384, 13107, 10922, 9362, 8192,
            7281, 6553, 5957, 5461, 5041, 4681, 4369, 4096,
            3855, 3640, 3449, 3276, 3120, 2978, 2849, 2730,
            2621, 2520, 2427, 2340, 2259, 2184, 2114, 2048
        };
        return dy <= 32 ? table[dy] : 65536 / dy;
    }
    template<bool Unit>
    inline void ribbonRow(Work& line, const Prim::Column* row, int n, int dx, int t, int clipLo, int clipHi) {
        const int u = 65536 - t;
        auto edge = [dx, t, u](int a, int b) {
            if constexpr (Unit) return dx + ((a + b + 1) >> 1);
            else return dx + ((a * u + b * t + 32768) >> 16);
        };
        Prim::Column cur = row[0];
        int x = edge(cur.upper, cur.lower);
        const int stop = edge(row[n].upper, row[n].lower);
        const int cx0 = max(x, clipLo), cx1 = min(stop, clipHi);
        if (cx0 >= cx1) return;
        const int state = classify(line, unsigned(cx0), unsigned(cx1));
        if (state == 0) return;
        if (state == 1) {
            unsigned color = ~0u;
            unsigned curK = unsigned(cx0) >> 5;
            uint32_t curBits = 0;
            uint32_t* const edgeMask = line.edge;
            uint16_t* const colBuf = line.color;
            auto mark = [&](int at, uint16_t c) {
                if (color == c) return;
                const unsigned k = unsigned(at) >> 5;
                if (k != curK) {
                    if (curBits) { edgeMask[curK] |= curBits; curBits = 0; }
                    curK = k;
                }
                curBits |= 1u << (at & 31);
                colBuf[at] = c;
                color = c;
            };
            if (x >= clipLo && stop <= clipHi) {
                int prevLT = Unit ? 0 : cur.lower * t + 32768;
                for (int i = 0; i < n; ++i) {
                    const Prim::Column nxt = row[i + 1];
                    int mid, end;
                    if constexpr (Unit) {
                        mid = dx + ((nxt.upper + cur.lower + 1) >> 1);
                        end = dx + ((nxt.upper + nxt.lower + 1) >> 1);
                    } else {
                        const int nu = nxt.upper * u;
                        mid = dx + ((nu + prevLT) >> 16);
                        prevLT = nxt.lower * t + 32768;
                        end = dx + ((nu + prevLT) >> 16);
                    }
                    if (x < mid) mark(x, cur.a);
                    if (mid < end) mark(mid, cur.b);
                    x = end;
                    cur = nxt;
                }
            } else {
                int prevLT = Unit ? 0 : cur.lower * t + 32768;
                for (int i = 0; i < n; ++i) {
                    const Prim::Column nxt = row[i + 1];
                    int mid, end;
                    if constexpr (Unit) {
                        mid = dx + ((nxt.upper + cur.lower + 1) >> 1);
                        end = dx + ((nxt.upper + nxt.lower + 1) >> 1);
                    } else {
                        const int nu = nxt.upper * u;
                        mid = dx + ((nu + prevLT) >> 16);
                        prevLT = nxt.lower * t + 32768;
                        end = dx + ((nu + prevLT) >> 16);
                    }
                    if (end > clipLo && x < clipHi) {
                        const int a0 = max(x, clipLo), a1 = min(mid, clipHi);
                        if (a0 < a1) mark(a0, cur.a);
                        const int b0 = max(mid, clipLo), b1 = min(end, clipHi);
                        if (b0 < b1) mark(b0, cur.b);
                    }
                    x = end;
                    cur = nxt;
                    if (x >= clipHi) break;
                }
            }
            if (curBits) edgeMask[curK] |= curBits;
            return;
        }
        int prevLT = Unit ? 0 : cur.lower * t + 32768;
        for (int i = 0; i < n; ++i) {
            const Prim::Column nxt = row[i + 1];
            const int nu = Unit ? 0 : nxt.upper * u;
            const int nlt = Unit ? 0 : nxt.lower * t + 32768;
            const int end = Unit ? dx + ((nxt.upper + nxt.lower + 1) >> 1) : dx + ((nu + nlt) >> 16);
            if (end > clipLo && x < clipHi) {
                const int s0 = max(x, clipLo), s1 = min(end, clipHi) - 1;
                const unsigned k0 = unsigned(s0) >> 5;
                if (k0 != (unsigned(s1) >> 5) || line.cover[k0] != ~0u) {
                    const int mid = Unit ? dx + ((nxt.upper + cur.lower + 1) >> 1) : dx + ((nu + prevLT) >> 16);
                    const int a0 = max(x, clipLo), a1 = min(mid, clipHi);
                    if (a0 < a1) shortSpan(line, unsigned(a0), unsigned(a1 - 1), cur.a);
                    const int b0 = max(mid, clipLo), b1 = min(end, clipHi);
                    if (b0 < b1) shortSpan(line, unsigned(b0), unsigned(b1 - 1), cur.b);
                }
            }
            x = end;
            cur = nxt;
            prevLT = nlt;
            if (x >= clipHi) break;
        }
    }
    // Faixa em modo frente-para-tras (rows ativo): dispensa span() e trata
    // altura 1 sem multiplicacao, linhas ja cobertas e faixas recortadas.
    __attribute__((noinline)) void ribbonFront(const Prim& p, int clipLo, int clipHi) {
        const auto* row = p.mesh.row;
        const int first = max(top, int(p.y[0])), last = min(bottom, int(p.y[1]));
        if (first >= last) return;
        const int dy = p.y[1] - p.y[0];
        const int dx = p.mesh.dx, n = p.mesh.count;
        if (dy == 1) {
            ribbonRow<true>(work[first - top], row, n, dx, 32768, clipLo, clipHi);
            return;
        }
        const int step = ribbonStep(dy);
        int t = (first - p.y[0]) * step + (step >> 1);
        for (int y = first; y < last; ++y, t += step)
            ribbonRow<false>(work[y - top], row, n, dx, t, clipLo, clipHi);
    }
    // Interpolar as duas arestas e a diagonal no centro da linha. Cada
    // aresta direita e compartilhada com o proximo par, sem sobreposicao.
    void ribbon(const Prim& p) {
        if (rows) { ribbonFront(p, 0, screen->w); return; }
        const auto* row = p.mesh.row;
        const int first = max(top,p.y[0]), last = min(bottom,p.y[1]);
        const int dy = p.y[1] - p.y[0];
        const int step = dy == 1 ? 65536 : ribbonStep(dy);
        for (int y = first; y < last; ++y) {
            const int t = (y-p.y[0])*step + step/2;
            const auto edge = [t,dx=p.mesh.dx](int a, int b) { return dx + a + (((b-a)*t+32768)>>16); };
            int x = edge(row[0].upper,row[0].lower);
            const int n = p.mesh.count;
            const int stop = edge(row[n].upper,row[n].lower);
            if (x >= stop) continue;
            for (int i = 0; i < n; ++i) {
                const int mid = edge(row[i+1].upper,row[i].lower);
                const int end = edge(row[i+1].upper,row[i+1].lower);
                if (x < mid) fill(y,x,mid,row[i].a);
                if (mid < end) fill(y,mid,end,row[i].b);
                x = end;
            }
        }
    }
    __attribute__((noinline)) void drawRectFront(const Prim& p, int clipLo, int clipHi) {
        const int first = max(int(p.y[0]), top), last = min(int(p.y[1]), bottom);
        const int x0 = max(int(p.x[0]), clipLo), x1 = min(int(p.x[1]), clipHi);
        if (first >= last || x0 >= x1) return;
        const uint16_t color = p.color;
        const unsigned k0 = unsigned(x0) >> 5, k1 = unsigned(x1 - 1) >> 5;
        const uint32_t m0 = ~0u << (x0 & 31), m1 = ~0u >> (31 - ((x1 - 1) & 31));
        Work* line = work + (first - top);
        Work* const stop = line + (last - first);
        if (k0 == k1) {
            const uint32_t mask = m0 & m1;
            for (; line != stop; ++line) {
                const uint32_t cov = line->cover[k0];
                if (cov == ~0u) continue;
                const uint32_t fresh = mask & ~cov;
                if (!fresh) continue;
                uint32_t starts = fresh & ~(fresh << 1);
                line->cover[k0] = cov | fresh;
                line->edge[k0] |= starts;
                uint16_t* tone = line->color + (k0 << 5);
                do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
            }
            if (mask == ~0u && first == top && last == bottom) closed |= 1u << k0;
            return;
        }
        for (; line != stop; ++line) insert(*line, unsigned(x0), unsigned(x1), color);
        if (first == top && last == bottom) {
            const unsigned cFirst = m0 == ~0u ? k0 : k0 + 1;
            const unsigned cLast = m1 == ~0u ? k1 : k1 - 1;
            if (cFirst <= cLast) closed |= (~0u << cFirst) & (~0u >> (31 - cLast));
        }
    }
    // Folha sem chamada externa: toda a janela aberta cai em uma unica palavra.
    __attribute__((noinline)) void drawTriWord(const Prim& p, unsigned k, int clipLo, int clipHi) {
        const int first = max(int(p.y[0]), top), last = min(int(p.y[2]), bottom);
        if (first >= last) return;
        const int major = p.slope[0];
        const uint16_t color = p.color;
        const unsigned base = k << 5;
        int l = p.x[0] * 65536 + major * (first - p.y[0]);
        Work* line = work + (first - top);
        const int mid = min(last, int(p.y[1]));
        auto paintRow = [&](Work& ln, int lv, int rv) {
            const int x0 = max(min(lv, rv) >> 16, clipLo), x1 = min(max(lv, rv) >> 16, clipHi);
            if (x0 > x1) return;
            const uint32_t cov = ln.cover[k];
            if (cov == ~0u) return;
            const uint32_t fresh = (~0u << (x0 & 31)) & (~0u >> (31 - (x1 & 31))) & ~cov;
            if (!fresh) return;
            uint32_t starts = fresh & ~(fresh << 1);
            ln.cover[k] = cov | fresh;
            ln.edge[k] |= starts;
            uint16_t* tone = ln.color + base;
            do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
        };
        if (first < mid) {
            const int slope = p.slope[1];
            int r = p.x[0] * 65536 + slope * (first - p.y[0]);
            for (Work* stop = work + (mid - top); line != stop; ++line, l += major, r += slope)
                paintRow(*line, l, r);
        }
        if (last > p.y[1]) {
            const int start2 = max(first, int(p.y[1]));
            const int slope = p.slope[2];
            int r = p.x[1] * 65536 + slope * (start2 - p.y[1]);
            for (Work* stop = work + (last - top); line != stop; ++line, l += major, r += slope)
                paintRow(*line, l, r);
        }
    }
    __attribute__((noinline)) void drawTriFront(const Prim& p, int clipLo, int clipHi) {
        const int first = max(int(p.y[0]), top), last = min(int(p.y[2]), bottom);
        if (first >= last) return;
        const int major = p.slope[0];
        const uint16_t color = p.color;
        int l = p.x[0] * 65536 + major * (first - p.y[0]);
        Work* line = work + (first - top);
        const int mid = min(last, int(p.y[1]));
        if (first < mid) {
            const int slope = p.slope[1];
            int r = p.x[0] * 65536 + slope * (first - p.y[0]);
            for (Work* stop = work + (mid - top); line != stop; ++line, l += major, r += slope) {
                const int x0 = max(min(l, r) >> 16, clipLo), x1 = min(max(l, r) >> 16, clipHi);
                if (x0 > x1) continue;
                shortSpan2(*line, unsigned(x0), unsigned(x1), color);
            }
        }
        if (last > p.y[1]) {
            const int start2 = max(first, int(p.y[1]));
            const int slope = p.slope[2];
            int r = p.x[1] * 65536 + slope * (start2 - p.y[1]);
            for (Work* stop = work + (last - top); line != stop; ++line, l += major, r += slope) {
                const int x0 = max(min(l, r) >> 16, clipLo), x1 = min(max(l, r) >> 16, clipHi);
                if (x0 > x1) continue;
                shortSpan2(*line, unsigned(x0), unsigned(x1), color);
            }
        }
    }
    // Linhas de uma faixa rigida. Mesma cobertura da diagonal e das
    // bordas de ribbon(), com os trechos de cor igual ja unidos.
    __attribute__((noinline)) void cachedClip(const Prim& p, int clipLo, int clipHi) {
        const int dx = p.x[2];
        for (int y = max(top,p.y[0]); y < min(bottom,p.y[1]); ++y) {
            const auto& line = p.lines[y-p.y[0]];
            const auto* a = line.start;
            if (!line.count) continue;
            const auto* stop = a + line.count;
            const int x = a->x + dx, end = stop->x + dx;
            const int cx0 = max(x, clipLo), cx1 = min(end, clipHi);
            if (cx0 >= cx1) continue;
            if (!rows) {
                for (; a < stop; ++a) fill(y, a->x + dx, a[1].x + dx, a->color);
                continue;
            }
            auto& dst = work[y-top];
            const int state = classify(dst, unsigned(cx0), unsigned(cx1));
            if (!state) continue;
            if (state == 1) {
                unsigned curK = unsigned(cx0) >> 5;
                uint32_t curBits = 0;
                uint32_t* const edgeMask = dst.edge;
                uint16_t* const colBuf = dst.color;
                auto mark = [&](int at, uint16_t c) {
                    const unsigned k = unsigned(at) >> 5;
                    if (k != curK) {
                        if (curBits) { edgeMask[curK] |= curBits; curBits = 0; }
                        curK = k;
                    }
                    curBits |= 1u << (at & 31);
                    colBuf[at] = c;
                };
                if (x >= clipLo && end <= clipHi) {
                    for (; a < stop; ++a) mark(a->x + dx, a->color);
                } else {
                    for (; a < stop; ++a) {
                        const int r0 = max(a->x + dx, clipLo), r1 = min(a[1].x + dx, clipHi);
                        if (r0 < r1) mark(r0, a->color);
                        if (a[1].x + dx >= clipHi) break;
                    }
                }
                if (curBits) edgeMask[curK] |= curBits;
            } else {
                for (; a < stop; ++a) {
                    const int r0 = max(a->x + dx, clipLo), r1 = min(a[1].x + dx, clipHi);
                    if (r0 < r1) shortSpan(dst, unsigned(r0), unsigned(r1 - 1), a->color);
                    if (a[1].x + dx >= clipHi) break;
                }
            }
        }
    }
    void cached(const Prim& p) { cachedClip(p, 0, screen->w); }
    void draw(const Prim& p) {
        if (p.kind == Prim::Triangle) {
            if (rows) { drawTriFront(p, 0, screen->w - 1); return; }
            if (p.y[0] < p.y[1] && p.y[1] > top && p.y[0] < bottom)
                half(p, p.x[0], p.y[0], p.y[0], p.y[1], p.slope[1]);
            if (p.y[1] < p.y[2] && p.y[2] > top && p.y[1] < bottom)
                half(p, p.x[1], p.y[1], p.y[1], p.y[2], p.slope[2]);
        } else if (p.kind == Prim::Ribbon) {
            ribbon(p);
        } else if (p.kind == Prim::Cached) {
            cached(p);
        } else if (p.kind == Prim::Rect) {
            if (rows) { drawRectFront(p, 0, screen->w); return; }
            for (int row = max(p.y[0],top); row < min(p.y[1],bottom); ++row)
                fill(row, p.x[0], p.x[1], p.color);
        } else {
            const int r = p.x[1];
            for (int row = max(p.y[0],top); row < min(p.y[1],bottom); ++row) {
                const int i = row - p.y[0] - r;
                float v = float(r * r - i * i);
#ifdef __riscv
                asm("fsqrt.s %0, %1" : "=f"(v) : "f"(v));
#else
                v = __builtin_sqrtf(v);
#endif
                span(row, p.x[0] - int(v), p.x[0] + int(v) + 1, p.color);
            }
        }
    }
    // Arestas Q16.16 para o caminho escalar/referencia sem mascara.
    __attribute__((noinline)) void half(const Prim& p, int x, int y, int from, int to, int slope) {
        const int first = max(from, top), last = min(to, bottom);
        if (first >= last) return;
        int l = p.x[0] * 65536 + p.slope[0] * (first - p.y[0]);
        int r = x * 65536 + slope * (first - y);
        for (int i = first; i < last; ++i, l += p.slope[0], r += slope)
            fill(i, min(l, r) >> 16, (max(l, r) >> 16) + 1, p.color);
    }
};
