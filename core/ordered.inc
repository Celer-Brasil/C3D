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
    enum Kind : uint8_t { Triangle, Rect, Disc, Ribbon };
    struct Column { int16_t upper, lower; uint16_t a, b; };
    union {
        int32_t slope[3];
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
    static constexpr int maxPrims = 2048, maxRefs = 6500, strip = 8, strips = (maxHeight+strip-1)/strip;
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
    Prim* add(Prim::Kind kind, int top, int bottom, uint16_t color) {
        if (count == maxPrims) { dropped = true; return nullptr; }
        for (int s = max(top,0) / strip, last = (min(bottom,height)-1) / strip; s <= last; ++s)
            ++first[s];
        Prim& p = prims[count++];
        p.kind = kind;
        p.color = color;
        return &p;
    }
    __attribute__((noinline)) void rect(int x, int y, int w, int h, uint16_t c) {
        if (w <= 0 || h <= 0 || x >= width || x + w <= 0 || y >= height || y + h <= 0) return;
        if (Prim* p = add(Prim::Rect,y,y+h,c)) {
            p->x[0] = int16_t(x); p->x[1] = int16_t(x+w);
            p->y[0] = int16_t(y); p->y[1] = int16_t(y+h);
        }
    }
    void disc(int x, int y, int r, uint16_t c) {
        if (r < 0 || x + r < 0 || x - r >= width || y + r < 0 || y - r >= height) return;
        if (Prim* p = add(Prim::Disc,y-r,y+r+1,c)) {
            p->x[0] = int16_t(x); p->x[1] = int16_t(r);
            p->y[0] = int16_t(y-r); p->y[1] = int16_t(y+r+1);
        }
    }
    static void order(Point& a, Point& b) {
        if (a.y > b.y) { Point t = a; a = b; b = t; }
    }
    // Vertices ate +-16000: a diferenca em Q16.16 cabe em 32 bits.
    __attribute__((noinline)) void tri(Point a, Point b, Point c, uint16_t color) {
        order(a, b); order(b, c); order(a, b);
        if (a.y >= height || c.y <= 0 || a.y == c.y ||
            (b.x-a.x)*(c.y-a.y) == (c.x-a.x)*(b.y-a.y) ||
            min(a.x,min(b.x,c.x)) >= width || max(a.x,max(b.x,c.x)) < 0) return;
        Prim* p = add(Prim::Triangle,a.y,c.y,color);
        if (!p) return;
        ++triangles;
        const Point v[] = {a,b,c};
        for (int i = 0; i < 3; ++i) { p->x[i] = int16_t(v[i].x); p->y[i] = int16_t(v[i].y); }
        p->slope[0] = (c.x - a.x) * 65536 / (c.y - a.y);
        p->slope[1] = a.y == b.y ? 0 : (b.x - a.x) * 65536 / (b.y - a.y);
        p->slope[2] = b.y == c.y ? 0 : (c.x - b.x) * 65536 / (c.y - b.y);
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
        auto* p = add(Prim::Ribbon,y0,y1,row[0].a);
        if (!p) return;
        p->x[0] = int16_t(max(l,0)); p->x[1] = int16_t(min(r,width));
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
    // frente. Cada faixa conserva a ordem do pintor.
    void finish() {
        unsigned total = 0;
        for (auto& n : first) { total += n; n = uint16_t(min(int(total),maxRefs)); }
        if (total > unsigned(maxRefs)) { dropped = true; return; }
        for (unsigned i = count; i--;) {
            const Prim& p = prims[i];
            const int end = p.kind == Prim::Triangle ? p.y[2] : p.y[1];
            int left, right;
            if (p.kind == Prim::Triangle) {
                left = min(p.x[0],min(p.x[1],p.x[2]));
                right = max(p.x[0],max(p.x[1],p.x[2]));
            } else if (p.kind != Prim::Disc) { left = p.x[0]; right = p.x[1]-1; }
            else { left = p.x[0] - p.x[1]; right = p.x[0] + p.x[1]; }
            const uint32_t ref = i << 16 | unsigned(max(left,0) >> 5) << 8 | unsigned(min(right,width-1) >> 5);
            for (int s = max(p.y[0],0) / strip, last = (min(end,height)-1) / strip; s <= last; ++s)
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
    struct Row { uint32_t overflow; uint32_t spans[maxSpans+1]; };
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
        for (int i = 0; i < 32; ++i) line.cover[i] = line.edge[i] = 0;
    }
    __attribute__((noinline)) static void insert(Work& line, unsigned x, unsigned end, uint16_t color) {
        unsigned k = x >> 5;
        const unsigned last = (end-1) >> 5;
        uint32_t mask = ~0u << (x & 31), carry = 0;
        for (;; ++k, mask = ~0u) {
            if (k == last) mask &= ~0u >> (31 - ((end-1) & 31));
            const uint32_t fresh = mask & ~line.cover[k];
            if (fresh) {
                uint32_t starts = fresh & ~(fresh << 1 | carry);
                line.cover[k] |= fresh;
                line.edge[k] |= starts;
                for (; starts; starts &= starts - 1)
                    line.color[k*32 + __builtin_ctz(starts)] = color;
            }
            if (k == last) return;
            carry = fresh >> 31;
        }
    }
    // Oclusao da faixa: colunas ja cobertas em todas as linhas. So as
    // palavras tocadas por uma primitiva alta sao refeitas, entao o mapa
    // pode atrasar e deixar desenhar a mais, nunca a menos.
    uint32_t closed = 0; // Um bit por grupo de 32 pixels.
    void drawFront(const Prim* prims, const uint32_t* refs, unsigned count) {
        const int height = bottom - top;
        while (count--) {
            const uint32_t ref = refs[count];
            const unsigned from = ref >> 8 & 255, last = ref & 255;
            uint32_t open = (~0u << from) & (~0u >> (31-last)) & ~closed;
            if (!open) continue;
            const Prim& p = prims[ref >> 16];
            draw(p);
            const int y0 = p.y[0], y1 = p.kind == Prim::Triangle ? p.y[2] : p.y[1];
            if (min(y1,bottom) - max(y0,top) < 5) continue;
            for (; open; open &= open-1) {
                const unsigned k = __builtin_ctz(open);
                int i = 0;
                while (i < height && work[i].cover[k] == ~0u) ++i;
                if (i == height) closed |= 1u << k;
            }
        }
    }
    // Le os bits em ordem de X e junta vizinhos da mesma cor. Devolve o
    // numero de trechos, ou zero se a linha passar do limite.
    unsigned pack(const Work& line, uint32_t* now) const {
        const unsigned width = screen->w;
        unsigned n = 0;
        uint32_t color = ~0u;
        for (unsigned k = 0; k < width >> 5; ++k)
            for (uint32_t bits = line.edge[k]; bits; bits &= bits - 1) {
                const unsigned x = k*32 + __builtin_ctz(bits);
                const uint32_t tone = line.color[x];
                if (tone == color) continue;
                if (n == maxSpans) return 0;
                color = tone;
                now[n++] = x << 16 | color;
            }
        now[n] = width << 16;
        return n;
    }
    void emit(int y, int x, int end, uint16_t color) {
        if (!color) return;
        // Deltas de aresta: quase todos tem poucos pixels.
        if (end - x < 8) {
            auto* dst = screen->px + screen->stride * y;
            const uint16_t raw = swap565(color);
            do dst[x] = raw; while (++x < end);
        } else fill(y,x,end,color);
    }
    // Escreve so os pixels cuja cor mudou desde a ultima vez neste buffer e
    // atualiza o historico no lugar, tambem so onde mudou.
    void flush(int y) {
        auto& line = work[y - top];
        const unsigned width = screen->w;
        // O que ninguem cobriu fica sem pixel (a agua do PPA, por exemplo).
        uint32_t full = ~0u;
        for (unsigned k = 0; k < width >> 5; ++k) full &= line.cover[k];
        if (~full) insert(line,0,width,0);
        uint32_t now[maxSpans+1];
        const unsigned count = pack(line,now);
        auto& row = rows[y];
        if (!count) {
            // Acima do limite: escrever inteira e nao guardar historico.
            row.overflow = true;
            unsigned start = 0;
            for (unsigned x = 1; x <= width; ++x)
                if (x == width || (line.edge[x >> 5] >> (x & 31) & 1)) {
                    emit(y,start,x,line.color[start]);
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
            delta(y,now+from,row.spans+from);
        }
        else for (unsigned i = 0; i < count; ++i)
            emit(y, now[i] >> 16, now[i+1] >> 16, uint16_t(now[i]));
        row.overflow = false;
        for (unsigned i = changed; i <= count; ++i) row.spans[i] = now[i];
    }
    void delta(int y, const uint32_t* a, const uint32_t* b) {
        const unsigned width = screen->w;
        unsigned x = *a >> 16, start = x;
        uint16_t pending = 0;
        for (;;) {
            // Mesmo inicio, cor e fim nas duas listas: nada a escrever.
            if (!pending) while (*a == *b && a[1] == b[1]) {
                x = a[1] >> 16;
                if (x == width) return;
                ++a; ++b;
            }
            const unsigned ea = a[1] >> 16, eb = b[1] >> 16;
            const uint16_t color = uint16_t(*a) == uint16_t(*b) ? 0 : uint16_t(*a);
            if (color != pending) {
                emit(y,start,x,pending);
                start = x;
                pending = color;
            }
            x = ea < eb ? ea : eb;
            if (x == width) break;
            if (ea == x) ++a;
            if (eb == x) ++b;
        }
        emit(y,start,width,pending);
    }
    // Fim inclusivo. A maioria das faces pequenas cabe em uma palavra.
    static inline void shortSpan(Work& line, unsigned x0, unsigned x1, uint16_t color) {
        const unsigned k = unsigned(x0) >> 5;
        if (k != unsigned(x1) >> 5) {
            insert(line,x0,x1+1,color);
            return;
        }
        const uint32_t cover = line.cover[k];
        const uint32_t fresh = (~0u << (x0 & 31)) & (~0u >> (31 - (x1 & 31))) & ~cover;
        if (!fresh) return;
        uint32_t starts = fresh & ~(fresh << 1);
        line.cover[k] = cover | fresh;
        line.edge[k] |= starts;
        uint16_t* tone = line.color + k*32;
        do tone[__builtin_ctz(starts)] = color; while (starts &= starts - 1);
    }
    void span(int y, int x, int end, uint16_t color) {
        if (!rows) { fill(y,x,end,color); return; }
        x = max(x,0);
        end = min(end,screen->w);
        if (end <= x) return;
        shortSpan(work[y - top],x,end-1,color);
    }
    __attribute__((noinline)) void fill(int y, int x, int end, uint16_t color) {
        x = max(0, x);
        int n = min(screen->w, end) - x;
        if (n <= 0) return;
        auto* dst = screen->px + screen->stride * y + x;
        const uint16_t raw = swap565(color);
#if defined(__riscv_xespv)
        if (vector && n >= 16) {
            while (uintptr_t(dst) & 15) { *dst++ = raw; --n; }
            // XespV: broadcast de um RGB565 e oito pixels por store.
            // a0 e a1 sao registradores aceitos pelas instrucoes PIE.
            alignas(16) const uint16_t value = raw;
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
        while (n >= 2) {
            *reinterpret_cast<Pair*>(dst) = two;
            dst += 2;
            n -= 2;
        }
        if (n) *dst = raw;
    }
    // Uma faixa livre cobre um unico intervalo. Reservar os pixels em
    // bloco e marcar apenas as trocas de cor, sem testar cada face.
    static bool reserve(Work& line, unsigned x, unsigned end) {
        const unsigned first = x >> 5, last = (end-1) >> 5;
        const uint32_t left = ~0u << (x & 31), right = ~0u >> (31 - ((end-1) & 31));
        if (first == last) {
            if (line.cover[first] & left & right) return false;
            line.cover[first] |= left & right;
        } else {
            if ((line.cover[first] & left) || (line.cover[last] & right)) return false;
            for (unsigned k = first+1; k < last; ++k) if (line.cover[k]) return false;
            line.cover[first] |= left;
            line.cover[last] |= right;
            for (unsigned k = first+1; k < last; ++k) line.cover[k] = ~0u;
        }
        return true;
    }
    // Interpolar as duas arestas e a diagonal no centro da linha. Cada
    // aresta direita e compartilhada com o proximo par, sem sobreposicao.
    void ribbon(const Prim& p) {
        const auto* row = p.mesh.row;
        const int first = max(top,p.y[0]), last = min(bottom,p.y[1]);
        const int step = 65536 / (p.y[1]-p.y[0]);
        for (int y = first; y < last; ++y) {
            const int t = (y-p.y[0])*step + step/2;
            const auto edge = [t,dx=p.mesh.dx](int a, int b) { return dx + a + (((b-a)*t+32768)>>16); };
            int x = edge(row[0].upper,row[0].lower);
            const int n = p.mesh.count;
            const int stop = edge(row[n].upper,row[n].lower);
            if (x >= stop) continue;
            if (rows && x >= 0 && stop <= screen->w && reserve(work[y-top],x,stop)) {
                auto& line = work[y-top];
                unsigned color = ~0u;
                auto mark = [&](int at, uint16_t c) {
                    if (color == c) return;
                    line.edge[at >> 5] |= 1u << (at & 31);
                    line.color[at] = c;
                    color = c;
                };
                for (int i = 0; i < n; ++i) {
                    const int mid = edge(row[i+1].upper,row[i].lower);
                    const int end = edge(row[i+1].upper,row[i+1].lower);
                    if (x < mid) mark(x,row[i].a);
                    if (mid < end) mark(mid,row[i].b);
                    x = end;
                }
                continue;
            }
            for (int i = 0; i < n; ++i) {
                const int mid = edge(row[i+1].upper,row[i].lower);
                const int end = edge(row[i+1].upper,row[i+1].lower);
                if (x < mid) {
                    span(y,x,mid,row[i].a);
                }
                if (mid < end) {
                    span(y,mid,end,row[i].b);
                }
                x = end;
            }
        }
    }
    void draw(const Prim& p) {
        if (p.kind == Prim::Triangle) {
            half(p, p.x[0], p.y[0], p.y[0], p.y[1], p.slope[1]);
            half(p, p.x[1], p.y[1], p.y[1], p.y[2], p.slope[2]);
        } else if (p.kind == Prim::Ribbon) {
            ribbon(p);
        } else if (p.kind == Prim::Rect) {
            for (int row = max(p.y[0],top); row < min(p.y[1],bottom); ++row)
                span(row, p.x[0], p.x[1], p.color);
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
    // Arestas Q16.16. O recorte em Y avanca os dois acumuladores antes
    // do primeiro pixel da faixa. As divisoes ficaram no preparo.
    __attribute__((noinline)) void half(const Prim& p, int x, int y, int from, int to, int slope) {
        const int first = max(from, top), last = min(to, bottom);
        if (first >= last) return;
        int l = p.x[0] * 65536 + p.slope[0] * (first - p.y[0]);
        int r = x * 65536 + slope * (first - y);
        if (rows) {
            // Laco quente da cena: quase todo trecho cabe em uma palavra.
            const int width = screen->w, major = p.slope[0];
            const uint16_t color = p.color;
            Work* line = work + (first - top);
            for (Work* stop = line + (last - first); line != stop; ++line, l += major, r += slope) {
                const int x0 = max(min(l,r) >> 16,0), x1 = min(max(l,r) >> 16,width-1);
                if (x0 > x1) continue;
                shortSpan(*line,x0,x1,color);
            }
            return;
        }
        for (int i = first; i < last; ++i, l += p.slope[0], r += slope)
            span(i, min(l, r) >> 16, (max(l, r) >> 16) + 1, p.color);
    }
};
