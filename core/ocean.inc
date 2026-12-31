// Mesmas fases para a superficie projetada e os pontos de apoio do casco.
struct WavePhase { int a, b, c; };
static inline WavePhase wavePhase(Vec p, float t) {
    constexpr float freq = 65536.0f/6.2831853f;
    return {toInt(freq*(2.43f*p.x + .87f*p.y - 2.2f*t)),
            toInt(freq*(4.14f*p.x - 2.9f*p.y - 3.1f*t)),
            toInt(freq*(7.62f*p.x + 3.3f*p.y + 3.7f*t))};
}

static inline float waterLevel(Vec p, float t, float gain) {
    const auto [a,b,c] = wavePhase(p,t);
    return gain*(.096f*sine(a) + .048f*sine(b) + .016f*sine(c)) - .025f;
}

static void advanceOcean(State& s, float dt) {
    auto& sea = s.ocean;
    sea.time += dt;
    if (sea.time >= 628.31853f) sea.time -= 628.31853f;
    const float gain = 1 + .83f*sea.storm;
    const int steps = max(1, ceilInt(dt*100));
    const float h = dt/steps;
    for (auto mask = sea.hulls; mask; mask &= mask-1) {
        const int i = sizeof(mask)==4 ? __builtin_ctz(mask) : __builtin_ctzll(mask);
        if (!s.slotVisible(i)) continue;
        const auto& o = s.object[i];
        auto& hull = sea.hull[i];
        const Vec forward{cosine(o.yaw), sine(o.yaw), 0};
        const Vec bow = forward*hull.length;
        const Vec port = Vec{-forward.y,forward.x,0}*hull.width;
        const float a = waterLevel(o.pos + bow,sea.time,gain), b = waterLevel(o.pos - bow,sea.time,gain);
        const float l = waterLevel(o.pos + port,sea.time,gain), r = waterLevel(o.pos - port,sea.time,gain);
        const float level = (2*waterLevel(o.pos,sea.time,gain) + a+b+l+r)/6;
        // Aproximacao de atan para as pequenas inclinacoes do casco.
        const auto tilt = [](float x) { return x/(1 + .28f*x*x); };
        const Vec target{level - .024f, tilt((a-b)/(2*hull.length)), tilt((r-l)/(2*hull.width))};
        // Forca de restauracao proporcional a imersao, com arrasto viscoso.
        for (int j = 0; j < steps; ++j) {
            hull.velocity = hull.velocity + ((target-hull.pose)*196 - hull.velocity*21)*h;
            hull.pose = hull.pose + hull.velocity*h;
        }
    }
}

#ifndef C3D_OCEAN_TRIS
#define C3D_OCEAN_TRIS 10000
#endif

// Malha projetada. Dois aneis adjacentes de m e n segmentos formam m+n
// triangulos. Compartilhar os vertices entre faixas evita fendas nas mudancas
// de resolucao. A borda inferior permite tambem um numero impar de faces.
static bool prepareOcean(State& s, int strips) {
    auto& o = s.ocean;
    // Em escalas de 4x ou mais, cada fileira precisa de pelo menos
    // dois pixels por segmento. Evitar faces sem cobertura no modo reduzido.
    const int capacity = min(128,s.w/2);
    const int faces = clamp(C3D_OCEAN_TRIS - s.visible, 2*strips, 2*strips*capacity);
    if (s.eye.z < 1 || s.w < 128 || s.fwd.z + middleY(s)*s.up.z/s.zoom >= 0) return false;
    if (s.valid == 1)
        for (int i = 0; i < 256; ++i) {
            const int16_t w = int16_t(1024*sine(i<<8));
            o.wave[i] = w;
            o.wave6[i] = int16_t(w * 6);
            o.wave3[i] = int16_t(w * 3);
        }
    // Para cada altura possivel em milimetros, guardar o fator comum
    // de perspectiva. A grade tem milhares de vertices mas so 321 alturas.
    if (s.valid == 1 || o.lastEye != s.eye.z || o.lastStorm != o.storm) {
        const float amplitude=.001f*(1+.83f*o.storm);
        bool fixedOk = true;
        for (int i=-160;i<=160;++i) {
            const float f = s.eye.z/(s.eye.z+.025f-amplitude*i);
            o.factor[160+i] = f;
            if (f > 0.f && f < 3.99f) o.factorQ30[160+i] = uint32_t(f * 1073741824.0f + 0.5f);
            else { o.factorQ30[160+i] = 0; fixedOk = false; }
        }
        if (!fixedOk) o.factorQ30[0] = 0;
        o.lastEye=s.eye.z;
        o.lastStorm=o.storm;
    }
    int n = 1;
    while (n*4*strips < faces && n*2 < capacity) n *= 2;
    const int limit = min(2*n,capacity);
    int extra = faces/2 - n*strips;

    for (int j = 1; j < strips; ++j) {
        const int add = min(limit-n, extra);
        o.segments[j] = n + add;
        extra -= add;
    }
    // Um segmento numa linha interna conta para as duas faixas vizinhas.
    o.segments[strips] = n + extra + (faces&1);
    o.segments[0] = n + extra;
    return true;
}

// Projetar raios no plano medio, amostrar tres trens de ondas em coordenadas
// do mundo e deslocar o vertice ate a nova altura ao longo do mesmo raio.
// Interpolar 1/z nos triangulos, na mesma escala do restante da cena.
static void swellRow(const State& s, int y, int n, SwellPoint* out) {
    const auto& o = s.ocean;
    const Vec ray = s.fwd + s.up * ((middleY(s)-y)/s.zoom);
    const float distance = -s.eye.z / ray.z;
    const Vec step = s.right * (distance/s.zoom);
    const Vec start = s.eye + ray*distance - step*(s.w*.5f);
    const auto [a,b,c] = wavePhase(start,o.time);
    const auto [da,db,dc] = wavePhase(step,0);
    const float depth = kDepth * 256 / distance;
    const bool useFixed = o.factorQ30[0] != 0 && depth > 0.f && depth < 500000000.f;
    const uint32_t depth4 = useFixed ? uint32_t(toInt(depth * 4.0f)) : 0u;
    const int16_t* w6 = o.wave6;
    const int16_t* w3 = o.wave3;
    const int16_t* w1 = o.wave;
    if ((s.w % n) == 0) {
        const int stepX = s.w / n;
        const int stepA = da * stepX, stepB = db * stepX, stepC = dc * stepX;
        int pa = a, pb = b, pc = c, x = 0;
        if (useFixed) {
            const uint32_t* fq = o.factorQ30;
            for (int i = 0; i <= n; ++i, x += stepX, pa += stepA, pb += stepB, pc += stepC) {
                const int h = (w6[(pa>>8)&255] + w3[(pb>>8)&255] + w1[(pc>>8)&255]) >> 6;
                const int z = int((uint64_t(depth4) * fq[h+160]) >> 32);
                out[i] = {x, z, h};
            }
        } else {
            for (int i = 0; i <= n; ++i, x += stepX, pa += stepA, pb += stepB, pc += stepC) {
                const int h = (w6[(pa>>8)&255] + w3[(pb>>8)&255] + w1[(pc>>8)&255]) >> 6;
                out[i] = {x, toInt(depth*o.factor[h+160]), h};
            }
        }
        return;
    }
    const int dx = (s.w<<16)/n;
    for (int i=0; i<=n; ++i) {
        const int x = (i*dx+32768)>>16;
        const int h = (w6[((a+da*x)>>8)&255] + w3[((b+db*x)>>8)&255]
                     + w1[((c+dc*x)>>8)&255]) >> 6;
        const int z = useFixed ? int((uint64_t(depth4) * o.factorQ30[h+160]) >> 32)
                               : toInt(depth*o.factor[h+160]);
        out[i] = {x, z, h};
    }
}

static inline uint16_t waveColor(int sum, int slope, uint16_t water) {
    // Evitar a divisao pela area nos milhares de faces sem espuma.
    const int approx = sum + slope*6;
    if (unsigned(approx + 989) < 1730u) return water;
    const int light = sum/3 + slope*2;
    if (light < -330) return 0x0350;
    if (light < 248) return water;
    static constexpr uint16_t shades[] = {0x0cd5,0x1516,0x1597,0x1df8,0x3639,0x7f3b,0xcfff};
    return shades[min(6,(light-248)/8)];
}

// Em faixas de 128 segmentos (W=4), dois pares compartilham um bloco de 8 px.
// Pular blocos de agua pura fora da mascara de leitura elimina ~65% das escritas.
static uint64_t regularOcean4(Work& work, const SwellPoint* upper, const SwellPoint* lower, uint16_t water, uint64_t geometry, uint64_t needed) {
    uint32_t lo = 0, hi = 0;
    const uint32_t geoLo = uint32_t(geometry), geoHi = uint32_t(geometry >> 32);
    const uint32_t needLo = uint32_t(needed), needHi = uint32_t(needed >> 32);
    for (int t = 0; t < 64; ++t) {
        const int i = t * 2;
        const auto& a0 = upper[i];
        const auto& b0 = upper[i+1];
        const auto& b1 = upper[i+2];
        const auto& c0 = lower[i];
        const auto& d0 = lower[i+1];
        const auto& d1 = lower[i+2];
        const uint32_t ca0 = waveColor(a0.height+b0.height+c0.height, a0.height-c0.height, water);
        const uint32_t cd0 = waveColor(b0.height+c0.height+d0.height, b0.height-d0.height, water);
        const uint32_t ca1 = waveColor(b0.height+b1.height+d0.height, b0.height-d0.height, water);
        const uint32_t cd1 = waveColor(b1.height+d0.height+d1.height, b1.height-d1.height, water);
        const bool lit = (ca0 != water) | (cd0 != water) | (ca1 != water) | (cd1 != water);
        const uint32_t bit = 1u << (t & 31);
        const uint32_t needWord = t < 32 ? needLo : needHi;
        if (!lit && !(needWord & bit)) continue;
        if (lit) {
            if (t < 32) lo |= bit;
            else hi |= bit;
        }
        const int px0 = t * 8;
        const uint32_t occWord = t < 32 ? geoLo : geoHi;
        if (!(occWord & bit)) {
            if (ca0 == cd0 && ca1 == cd1 && ca0 == ca1) {
                #pragma GCC unroll 4
                for (int y = 0; y < 4; ++y) {
                    auto* line = work.px[y] + px0;
                    #pragma GCC unroll 8
                    for (int x = 0; x < 8; ++x) line[x] = ca0;
                }
                continue;
            }
            #pragma GCC unroll 4
            for (int y = 0; y < 4; ++y) {
                auto* line = work.px[y] + px0;
                const int mid = 3 - y;
                line[0] = 0 < mid ? ca0 : cd0;
                line[1] = 1 < mid ? ca0 : cd0;
                line[2] = 2 < mid ? ca0 : cd0;
                line[3] = cd0;
                line[4] = 0 < mid ? ca1 : cd1;
                line[5] = 1 < mid ? ca1 : cd1;
                line[6] = 2 < mid ? ca1 : cd1;
                line[7] = cd1;
            }
            continue;
        }
        const int ax0 = (b0.z-a0.z)/4, ay0 = (c0.z-a0.z)/4;
        const int dx0 = (c0.z-d0.z)/4, dy0 = (b0.z-d0.z)/4;
        const int ax1 = (b1.z-b0.z)/4, ay1 = (d0.z-b0.z)/4;
        const int dx1 = (d0.z-d1.z)/4, dy1 = (b1.z-d1.z)/4;
        #pragma GCC unroll 4
        for (int y = 0; y < 4; ++y) {
            auto* line = work.px[y] + px0;
            const int mid = 3 - y;
            int z = a0.z + (ax0+ay0)/2 + ay0*y;
            for (int x = 0; x < mid; ++x, z += ax0) line[x] = (uint32_t(z)>>8)<<16 | ca0;
            z = d0.z + (dx0+dy0)/2 + dy0*(3-y);
            for (int x = 3; x >= mid; --x, z += dx0) line[x] = (uint32_t(z)>>8)<<16 | cd0;
            z = b0.z + (ax1+ay1)/2 + ay1*y;
            for (int x = 0; x < mid; ++x, z += ax1) line[4+x] = (uint32_t(z)>>8)<<16 | ca1;
            z = d1.z + (dx1+dy1)/2 + dy1*(3-y);
            for (int x = 3; x >= mid; --x, z += dx1) line[4+x] = (uint32_t(z)>>8)<<16 | cd1;
        }
    }
    return (uint64_t(hi)<<32) | lo;
}

// Em faixas regulares a diagonal tem quatro cortes conhecidos. Os dois
// planos de 1/z partem dos extremos opostos da celula. Sem divisao por pixel.
template<int W>
static uint64_t regularOcean(Work& work, const SwellPoint* upper, const SwellPoint* lower, int n, uint16_t water, uint64_t geometry, uint64_t needed) {
    uint32_t lo = 0, hi = 0;
    for (int i=0; i<n; ++i) {
        const auto& a = upper[i];
        const auto& b = upper[i+1];
        const auto& c = lower[i];
        const auto& d = lower[i+1];
        const uint32_t ca = waveColor((a.height+b.height+c.height), a.height-c.height, water);
        const uint32_t cd = waveColor((b.height+c.height+d.height), b.height-d.height, water);
        const int tile = i*W/8;
        const uint32_t bits = (W==16 ? 3u : 1u) << (tile&31);
        const bool lit = ca != water || cd != water;
        const uint32_t needWord = tile<32 ? uint32_t(needed) : uint32_t(needed>>32);
        if (!lit && !(needWord & bits)) continue;
        if (lit) {
            if (tile<32) lo |= bits;
            else hi |= bits;
        }
        // Nenhum outro objeto sobre estes pixels. A malha projetada do
        // oceano nao se sobrepoe a si mesma. Pintar os dois lados da
        // diagonal, dispensando a interpolacao de z que ninguem vai ler.
        const uint32_t occupied = tile<32 ? uint32_t(geometry) : uint32_t(geometry>>32);
        if (!(occupied & bits)) {
            if (ca==cd) {
                for (int y=0; y<4; ++y) {
                    auto* line=work.px[y]+i*W;
                    #pragma GCC unroll 16
                    for (int x=0;x<W;++x) line[x]=ca;
                }
                continue;
            }
            #pragma GCC unroll 4
            for (int y=0; y<4; ++y) {
                auto* line = work.px[y]+i*W;
                const int mid = (W*(7-2*y)+3)/8;
                #pragma GCC unroll 16
                for (int x=0; x<W; ++x) line[x] = x<mid ? ca : cd;
            }
            continue;
        }
        const int ax = (b.z-a.z)/W, ay = (c.z-a.z)/4;
        const int dx = (c.z-d.z)/W, dy = (b.z-d.z)/4;
        #pragma GCC unroll 4
        for (int y=0; y<4; ++y) {
            auto* line = work.px[y]+i*W;
            const int mid = (W*(7-2*y)+3)/8;
            int z = a.z + (ax+ay)/2 + ay*y;
            #pragma GCC unroll 16
            for (int x=0; x<mid; ++x,z+=ax) line[x] = (uint32_t(z)>>8)<<16 | ca;
            z = d.z + (dx+dy)/2 + dy*(3-y);
            #pragma GCC unroll 16
            for (int x=W-1; x>=mid; --x,z+=dx) line[x] = (uint32_t(z)>>8)<<16 | cd;
        }
    }
    return (uint64_t(hi)<<32) | lo;
}

// Cada nucleo pinta quatro faixas adjacentes. A borda inferior e a
// proxima borda superior, mesmo nas transicoes entre niveis de detalhe.
static constexpr int kOceanGroup = 4;
static uint64_t paintOcean(State& s, Work& work, int strip, int top, int bottom, uint64_t geometry = ~0ull, uint64_t needed = ~0ull, bool reuseTop = false) {
    auto& o = s.ocean;
    SwellPoint* a = work.sea[strip&1];
    SwellPoint* b = work.sea[(strip&1)^1];
    const int m = o.segments[strip], n = o.segments[strip+1];
    if (!reuseTop && strip % kOceanGroup == 0) swellRow(s,top,m,a);
    swellRow(s,bottom,n,b);
    int count = 0;
    const int rows = bottom-top;
    // Fora das cristas e cavas, o azul difuso e constante por faixa.
    uint16_t water = o.storm >= .5f
        ? (top < s.h/3 ? 0x2230 : top < s.h*2/3 ? 0x19cf : 0x118d)
        : (top < s.h/3 ? 0x0474 : top < s.h*2/3 ? 0x0453 : 0x0412);
#ifdef C3D_ATMOSPHERE
    // A espuma e as cristas conservam o brilho proprio a noite.
    if (work.lightFaces) water = sun(work,water);
#endif
    if (m==n && rows==4 && s.pixelScale==2 && s.w==512) {
        o.painted[strip]=m+n;
        if (n==64) return regularOcean<8>(work,a,b,n,water,geometry,needed);
        if (n==128) return regularOcean4(work,a,b,water,geometry,needed);
        if (n==32) return regularOcean<16>(work,a,b,n,water,geometry,needed);
    }
    for (int i=0,j=0; i<m || j<n;) {
        const bool upper = j==n || (i<m && a[i+1].x <= b[j+1].x);
        const auto& start = upper ? a[i] : b[j];
        const auto& end = upper ? a[++i] : b[++j];
        const auto& tip = upper ? b[j] : a[i];
        const int width = end.x-start.x;
        const int slope = ((start.height+end.height)/2-tip.height)*(upper ? 1 : -1);
        const uint16_t color = waveColor((start.height+end.height+tip.height),slope,water);
        const int dx = (end.z-start.z)/width;
        const int dy = (tip.z-start.z - dx*(tip.x-start.x))/rows;
        bool covered = false;
        for (int k=0; k<rows; ++k) {
            const int weight = 2*k+1;
            int l = (start.x*(2*rows-weight)+tip.x*weight+rows-1)/(2*rows);
            int r = (end.x*(2*rows-weight)+tip.x*weight+rows-1)/(2*rows);
            if (l >= r) continue;
            covered = true;
            int z = start.z + dx*(l-start.x) + (dy*weight+dx)/2;
            auto* line = work.px[upper ? k : rows-1-k];
            for (;l<r;++l,z+=dx) line[l] = (uint32_t(z)>>8)<<16 | color;
        }
        count += covered;
    }
    o.painted[strip] = count;
    return ~0ull >> (63 - (s.w-1)/tileWidth(s));
}
