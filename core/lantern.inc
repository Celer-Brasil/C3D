// Lanterna em tempo real sobre fundos pre-renderizados (C3D_LANTERN).
//
// O fundo e indexado por paleta. Em vez de multiplicar pixels, cada bloco le
// uma de 32 paletas ja iluminadas, da penumbra ao facho cheio. A luz vive numa
// grade de 8x8 pixels com a posicao de mundo e a normal tiradas da profundidade
// do proprio fundo. Moveis e atores projetam sombra pela altura no plano do
// facho. So os blocos cujo nivel mudou desde o ultimo uso do buffer sao refeitos.
//
// Nivel em oitavos: 0..63 clareia a vinheta da penumbra, 64..252 soma a lanterna.

// O blob nao tem libc. Comparar palavras alinhadas sem chamar memcmp.
static inline bool sameWords(const void* a, const void* b, int bytes) {
    using Word = uint32_t __attribute__((may_alias));
    const auto* p = static_cast<const Word*>(a);
    const auto* q = static_cast<const Word*>(b);
    for (int i = 0; i < bytes/4; ++i) if (p[i] != q[i]) return false;
    return true;
}

static constexpr float kBurst = 2.4f; // alcance do clarao em metros, para nao refazer a tela inteira
static constexpr float kBeamSpan = 1.45f;   // tangente coberta pelas colunas de sombra

/** Tres paletas de referencia por cor: borda, centro e facho. Interpolar entre elas. */
static void lanternTones(State& s) {
    const Lantern& t = s.lantern;
    const float night = float(t.night) * (1.0f/255), dim = float(t.dim) * (1.0f/255);
    const float fade = float(s.fade) * (1.0f/256);
    const auto smooth = [](float a, float b, float x) {
        x = clamp((x-a)/(b-a), 0.0f, 1.0f);
        return x*x*(3-2*x);
    };
    for (int i = 0; i < 256; ++i) {
        const uint32_t v = s.view->palette[i];
        const float c[3] = {float(v >> 11)*(1.0f/31), float(v >> 5 & 63)*(1.0f/63), float(v & 31)*(1.0f/31)};
        const float lamp = smooth(0.48f, 0.97f, upper(c[0], upper(c[1], c[2])));
        const float gray = 0.26f*c[0] + 0.62f*c[1] + 0.12f*c[2];
        const float gain = 1.12f/root(gray + 0.05f), energy = dim + (1-dim)*0.55f*lamp;
        static constexpr float cold[3] = {0.44f, 0.63f, 0.82f}, floor[3] = {0, 0.012f, 0.025f};
        static constexpr float warm[3] = {1.16f, 1.05f, 0.86f}, mist[3] = {0.050f, 0.043f, 0.030f};
        static constexpr float top[3] = {31, 63, 31};
        int from[3], mid[3], lit[3];
        for (int k = 0; k < 3; ++k) {
            const float tone = (0.67f*c[k] + 0.33f*gray)*cold[k];
            const float mix = night*(1-lamp);
            const float edge = (c[k] + mix*(tone*0.42f + floor[k] - c[k]))*energy;
            const float centre = (c[k] + mix*(tone + floor[k] - c[k]))*energy;
            // O ganho recupera o material nas sombras do bake sem estourar os claros.
            const float glow = c[k]*gain*warm[k] + mist[k];
            const float scale = fade*top[k]*256;
            from[k] = toInt(edge*scale);
            mid[k] = toInt(centre*scale);
            lit[k] = toInt(lower(1.0f, upper(centre, glow))*scale);
        }
        for (int l = 0; l < 32; ++l) {
            int q[3];
            for (int k = 0; k < 3; ++k)
                q[k] = ((l < 8 ? from[k] + (mid[k]-from[k])*l/8 : mid[k] + (lit[k]-mid[k])*(l-8)/23) + (k == 1 ? 90 : 128)) >> 8;
            s.lut[l][i] = uint16_t(min(q[0],31) << 11 | min(q[1],63) << 5 | min(q[2],31));
        }
    }
}

struct LanternMap {
    State* s;
    int first;
    uint16_t seen[kSolids];
    uint8_t tall[kSolids][16];
};

/** Metade das linhas da grade: mundo, normal, vinheta e pontos sobre cada movel. */
static void mapHalf(void* arg) {
    auto& half = *static_cast<LanternMap*>(arg);
    State& s = *half.s;
    Lantern& t = s.lantern;
    auto& tall = half.tall;
    auto& seen = half.seen;
    const int w = int(s.room->w), h = int(s.room->h);
    const float zoom = 1.0f/(s.focal*float(w));
    const auto depthAt = [&](int x, int y) { return s.depth[min(y,h-1)*w + min(x,w-1)]; };
    const auto world = [&](int x, int y) {
        x = min(x,w-1); y = min(y,h-1);
        const float z = kDepth/float(max(1,int(s.depth[y*w+x])));
        return s.eye + (s.fwd + s.right*((float(x)+0.5f-0.5f*w)*zoom) + s.up*((0.5f*h-float(y)-0.5f)*zoom))*lower(z,30.0f);
    };
    for (int k = 0; k < kSolids; ++k) {
        seen[k] = 0;
        for (auto& bin : tall[k]) bin = 0;
    }
    for (int j = half.first; j < t.down; j += 2) for (int i = 0; i < t.across; ++i) {
        const int x = min(i*8,w-1), y = min(j*8,h-1);
        const Vec p = world(x,y);
        // Preferir o vizinho na mesma superficie para nao inventar normal na silhueta.
        const auto side = [&](int dx, int dy) {
            const int z = depthAt(x,y);
            const int a = x+dx < w && y+dy < h ? depthAt(x+dx,y+dy) : 0;
            const int b = x >= dx && y >= dy ? depthAt(x-dx,y-dy) : 0;
            const int da = a > z ? a-z : z-a, db = b > z ? b-z : z-b;
            return da <= db ? world(x+dx,y+dy)-p : p-world(x-dx,y-dy);
        };
        Vec n = unit(cross(side(0,3),side(3,0)));
        if (dot(n,s.eye-p) < 0) n = n*-1.0f;
        auto& q = s.shared.point[j*t.across+i];
        const auto mm = [](float v) { return int16_t(clamp(toInt(v*1024), -32767, 32767)); };
        q.x = mm(p.x); q.y = mm(p.y); q.z = mm(p.z);
        q.nx = int8_t(toInt(n.x*127)); q.ny = int8_t(toInt(n.y*127)); q.nz = int8_t(toInt(n.z*127));
        const float u = 2.0f*x/w-1, v = 2.0f*y/h-1;
        const float e = clamp((u*u+v*v-0.12f)*(1.0f/1.6f), 0.0f, 1.0f);
        q.base = uint8_t(toInt(63*(1-e*e*(3-2*e))));
        for (int k = 0; k < s.solids; ++k) {
            const float* r = s.solid[k];
            if (p.x < r[0]-.03f || p.x > r[2]+.03f || p.y < r[1]-.03f || p.y > r[3]+.03f) continue;
            uint8_t& bin = tall[k][clamp(toInt(p.z*5),0,15)];
            if (bin < 255) ++bin;
            ++seen[k];
        }
    }
}

/** Uma vez por corte de camera, nos dois nucleos. */
static void mapLantern(State& s, CelerIO* io) {
    Lantern& t = s.lantern;
    const int w = int(s.room->w), h = int(s.room->h);
    t.across = (w/8 + 8) & ~7; t.down = h/8 + 1;
    LanternMap even, odd;
    even.s = odd.s = &s;
    even.first = 0; odd.first = 1;
    const bool dual = io && io->forkFrame(io->ctx,mapHalf,&odd);
    mapHalf(&even);
    if (dual) io->joinFrame(io->ctx);
    else mapHalf(&odd);
    const auto depthAt = [&](int x, int y) { return s.depth[min(y,h-1)*w + min(x,w-1)]; };
    // Uma luminaria acima da mesa ocupa poucos pontos. Ignorar o topo isolado.
    for (int k = 0; k < s.solids; ++k) {
        int sum = 0, bin = 15;
        const int seen = even.seen[k] + odd.seen[k], enough = max(2, seen/8);
        while (bin > 0 && (sum += min(255,even.tall[k][bin]+odd.tall[k][bin])) < enough) --bin;
        t.height[k] = seen < 3 ? 0 : float(bin+1)*0.2f - 0.05f;
    }
    // Celulas que cruzam uma silhueta usam o canto da mesma superficie.
    for (int j = 0; j < t.down; ++j) for (int k = 0; k < 2; ++k) t.edge[j][k] = 0;
    for (int j = 0; j+1 < t.down; ++j) for (int i = 0; i+1 < t.across; ++i) {
        int lo = 65535, hi = 0;
        for (int k = 0; k < 4; ++k) {
            const int z = depthAt((i+(k&1))*8,(j+(k>>1))*8);
            lo = min(lo,z); hi = max(hi,z);
        }
        if ((hi-lo)*9 > hi) t.edge[j][i>>6] |= 1ull << (i&63);
    }
}

/** Colunas de sombra em tangente lateral. Guardar os tres obstaculos mais proximos. */
static void lanternShadows(State& s) {
    Lantern& t = s.lantern;
    const Vec f = t.ahead, r = {f.y, -f.x, 0};
    for (int c = 0; c < Lantern::Columns; ++c) {
        auto* list = t.block[c];
        for (int k = 0; k < Lantern::Depth; ++k) list[k] = {1e6f, 0};
        const float u = (float(c)+0.5f)*(2*kBeamSpan/Lantern::Columns)-kBeamSpan;
        const Vec d = f + r*u;
        const auto add = [&](float at, float height) {
            if (at < 0.12f || at >= list[Lantern::Depth-1].at) return;
            int k = Lantern::Depth-1;
            for (; k && list[k-1].at > at; --k) list[k] = list[k-1];
            list[k] = {at, (height-t.origin.z)/at};
        };
        const float ix = 1.0f/(size(d.x) < 1e-5f ? 1e-5f : d.x), iy = 1.0f/(size(d.y) < 1e-5f ? 1e-5f : d.y);
        for (int k = 0; k < s.solids; ++k) {
            if (t.height[k] < 0.25f) continue;
            const float* q = s.solid[k];
            const float a = (q[0]-t.origin.x)*ix, b = (q[2]-t.origin.x)*ix;
            const float g = (q[1]-t.origin.y)*iy, h = (q[3]-t.origin.y)*iy;
            const float in = upper(lower(a,b),lower(g,h)), out = lower(upper(a,b),upper(g,h));
            if (in < out && in > 0) add(in, t.height[k]);
        }
        const float square = 1+u*u;
        for (int k = 0; k < t.bodies; ++k) {
            const auto& o = t.body[k];
            const float fx = o.x-t.origin.x, fy = o.y-t.origin.y;
            const float along = (fx*d.x+fy*d.y)/square;
            const float dx = fx-d.x*along, dy = fy-d.y*along, off = dx*dx+dy*dy;
            if (along > 0 && off < o.r*o.r) add(along, o.height);
        }
    }
}

// Um degrau pequeno de luz nao se nota por alguns quadros, mas refaria blocos em
// toda a sala. Cada banda de linhas espera a vez. Mudancas grandes entram na hora.
#ifndef C3D_LANTERN_WAIT
#define C3D_LANTERN_WAIT 12
#define C3D_LANTERN_STEP 36
#endif
#ifndef C3D_LANTERN_SWEEP
#define C3D_LANTERN_SWEEP 3
#endif
struct LanternHalf { State* s; int first; uint8_t late[Lantern::Cells], moved[Lantern::Cells]; };
static void lightHalf(void* arg) {
    auto& half = *static_cast<LanternHalf*>(arg);
    Lantern& t = half.s->lantern;
    const Vec o = t.origin, f = t.ahead;
    const float glow = t.glowRadius > 0 ? 1/(t.glowRadius*t.glowRadius) : 0;
    const float near2 = t.burst > 0 ? kBurst*kBurst : t.glowRadius*t.glowRadius, wide = t.outer*t.outer;
    const float width = 1/(t.outer*t.outer-t.inner*t.inner);
    const float columns = Lantern::Columns/(2*kBeamSpan);
    for (int j = half.first; j < t.down; j += 2) {
        const auto* q = half.s->shared.point + j*t.across;
        auto* out = t.level + j*t.across;
        const bool turn = t.all || (t.burst <= 0 && (t.beat + (j >> 4)*2) % C3D_LANTERN_WAIT == 0);
        const int group = (j >> 3)*(t.across >> 3);
        for (int i = 0; i < t.across; ++i, ++q) {
            const int cell = group + (i >> 3);
            if (!(i & 7)) {
                // Blocos em xadrez: metade da conta por quadro enquanto so a pose muda.
                // O facho espera enquanto o clarao acende ou apaga.
                const bool wait = t.hold ? !(t.inside[cell] & 2) : t.half && (((i >> 3) + (j >> 3) + t.beat) & 1);
                if (wait) half.late[cell] |= t.inside[cell] | t.busy[cell];
                if (wait || (!t.inside[cell] && !t.busy[cell])) { i += 7; q += 7; continue; }
            }
            const float dx = float(q->x)*(1.0f/1024)-o.x, dy = float(q->y)*(1.0f/1024)-o.y, dz = float(q->z)*(1.0f/1024)-o.z;
            const float along = dx*f.x+dy*f.y, square = dx*dx+dy*dy+dz*dz;
            // Rejeitar o facho sem raiz nem divisao. A maioria da sala fica fora do cone.
            bool beam = t.power > 0 && along > 0.05f;
            if (beam) {
                const float side = dx*f.y-dy*f.x, rise = dz-t.pitch*along;
                beam = side*side+rise*rise < wide*along*along;
            }
            float light = 0;
            if (beam || square < near2) {
                const float facing = upper(0.0f, -(dx*q->nx+dy*q->ny+dz*q->nz)*(1.0f/127)/root(square+0.01f));
                if (square*glow < 1) { const float k = 1-square*glow; light = t.glow*k*k*(0.35f+0.65f*facing); }
                if (t.burst > 0) { const float k = upper(0.0f,1-square*(1/(kBurst*kBurst))); light += t.burst*k*(0.35f+0.65f*facing); }
                if (beam) {
                    const float inverse = 1/along, u = (dx*f.y-dy*f.x)*inverse, v = dz*inverse;
                    const float aim = v-t.pitch, spread = u*u+aim*aim;
                    if (spread < t.outer*t.outer) {
                        float k = lower(1.0f,(t.outer*t.outer-spread)*width);
                        k *= t.power*(0.30f+0.70f*facing)/(1+square*t.falloff);
                        // Misturar duas colunas da sombra evita degraus na borda vertical.
                        const float place = upper(0.0f,(u+kBeamSpan)*columns-0.5f);
                        const int c = min(toInt(place),Lantern::Columns-2);
                        const auto open = [&](const Lantern::Block* list) {
                            float clear = 1;
                            for (int d = 0; d < Lantern::Depth && list[d].at < along-0.10f; ++d) {
                                const float cover = (list[d].slope-v)*along; // metros abaixo da borda
                                if (cover > 0) clear *= upper(0.0f,1-cover*4);
                            }
                            return clear;
                        };
                        const float left = open(t.block[c]);
                        light += k*(left + (open(t.block[c+1])-left)*lower(1.0f,place-float(c)));
                    }
                }
            }
            const int level = int(q->base) + toInt(lower(light,1.0f)*188);
            const uint8_t next = uint8_t(min(248,level+2) & ~7); // o bilinear e o pontilhado escondem o degrau
            if (next == out[i]) continue;
            const int jump = next > out[i] ? next-out[i] : out[i]-next;
            if (turn || jump >= C3D_LANTERN_STEP) { out[i] = next; half.moved[cell] = 1; }
            else half.late[cell] = 1;
        }
    }
}

/** Esfera que envolve os pontos de cada bloco da grade. */
static void lanternBounds(State& s, int cells) {
    Lantern& t = s.lantern;
    const int columns = t.across >> 3;
    for (int c = 0; c < cells; ++c) {
        const int left = (c%columns)*8, top = (c/columns)*8, bottom = min(top+8,t.down);
        float lo[3] = {1e6f,1e6f,1e6f}, hi[3] = {-1e6f,-1e6f,-1e6f};
        for (int j = top; j < bottom; ++j) for (int i = left; i < left+8; ++i) {
            const auto& q = s.shared.point[j*t.across+i];
            const float p[3] = {float(q.x)*(1.0f/1024),float(q.y)*(1.0f/1024),float(q.z)*(1.0f/1024)};
            for (int k = 0; k < 3; ++k) { lo[k] = lower(lo[k],p[k]); hi[k] = upper(hi[k],p[k]); }
        }
        const Vec d = Vec{hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2]}*0.5f;
        t.bound[c] = {lo[0]+d.x, lo[1]+d.y, lo[2]+d.z, root(dot(d,d))+0.01f};
        t.busy[c] = t.moved[0][c] = t.moved[1][c] = 1;
    }
}

/** Testa cada esfera contra o cone, o brilho proximo e o clarao, com folga. */
static void lanternInside(Lantern& t, int cells) {
    const Vec f = t.ahead;
    const float near = t.burst > 0 || t.hold ? upper(kBurst,t.glowRadius) : t.glow > 0 ? t.glowRadius : 0;
    const float slope = root(1+t.pitch*t.pitch)+t.outer;
    for (int c = 0; c < cells; ++c) {
        const auto& b = t.bound[c];
        const float dx = b.x-t.origin.x, dy = b.y-t.origin.y, dz = b.z-t.origin.z;
        const float reach = near+b.r, along = dx*f.x+dy*f.y;
        const bool close = near > 0 && dx*dx+dy*dy+dz*dz < reach*reach;
        bool in = close;
        if (!in && t.power > 0 && along > -b.r) {
            const float side = dx*f.y-dy*f.x, rise = dz-t.pitch*along;
            const float limit = upper(along,-b.r)*t.outer+b.r*slope;
            in = limit > 0 && side*side+rise*rise < limit*limit;
        }
        t.inside[c] = uint8_t(in | close << 1);
    }
}

/** Atualiza a grade depois das poses e marca os blocos que mudaram no buffer atual. */
static void prepareLantern(State& s, CelerIO* io, int ms) {
    Lantern& t = s.lantern;
    s.light[kLights-1] = {};
    if (!s.view || !t.on) return;
    t.all = t.fresh;
    if (ms > 0) ++t.beat;
    if (t.fresh) { mapLantern(s,io); t.fresh = false; }
    const int slot = t.slot;
    const bool held = slot >= 0 && s.object[slot].mesh >= 0;
    // O passo fino estabiliza a respiracao parada sem criar degraus ao mirar.
    const auto snap = [](float v, float n) { return float(floorInt(v*n+0.5f))/n; };
    Lantern::Key key{};
    if (held) {
        const Mat& j = s.joint[slot][t.bone];
        Vec ahead = j.x; ahead.z = 0;
        ahead = unit(ahead);
        const Vec at = j.o + ahead*t.offsetX + Vec{0,0,t.offsetZ};
        key.origin = {snap(at.x,64), snap(at.y,64), snap(at.z,64)};
        key.ahead = unit({snap(ahead.x,256), snap(ahead.y,256), 0});
    }
    // Num giro brusco cada pose dura um quadro e varre a sala inteira. Avancar o
    // facho a cada C3D_LANTERN_SWEEP quadros e chegar na hora quando o giro acaba.
    if (held && !t.all && t.key.power > 0 && t.beat % C3D_LANTERN_SWEEP != 0 &&
        dot(key.ahead,t.key.ahead) < 0.9945f) {
        key.origin = t.key.origin; key.ahead = t.key.ahead;
    }
    key.power = held ? t.strength : 0; key.glow = held ? t.glowStrength : 0; key.burst = held ? t.flash : 0;
    t.bodies = 0;
    for (int i = 0; i < s.shownCount; ++i) {
        const Object& o = s.object[s.order[i]];
        if (s.order[i] == slot || !(o.shadow > 0) || o.parent >= 0) continue;
        if (t.bodies == Lantern::Bodies) break;
        t.body[t.bodies++] = {snap(o.pos.x,64), snap(o.pos.y,64), 0.27f*o.scale, 1.72f*o.scale+o.pos.z};
    }
    for (int i = t.bodies; i < Lantern::Bodies; ++i) t.body[i] = {0,0,0,0};
    // Com o tempo parado a fila espera, e redesenhar o quadro da o mesmo resultado.
    const bool same = !t.stale && !(t.late && ms > 0) && sameWords(&key,&t.key,sizeof(key)) && sameWords(t.body,t.last,sizeof(t.body));
    if (!same) {
        // Clarao, corte de camera e apagar da lanterna mudam tudo no mesmo quadro.
        t.hold = ms > 0 && !t.all && key.burst != t.key.burst && key.power == t.key.power && key.glow == t.key.glow;
        t.half = ms > 0 && !t.all && key.burst == t.key.burst && key.power == t.key.power && key.glow == t.key.glow;
        t.key = key;
        for (int i = 0; i < Lantern::Bodies; ++i) t.last[i] = t.body[i];
        t.origin = key.origin; t.ahead = key.ahead;
        t.power = key.power; t.glow = key.glow; t.burst = key.burst;
        if (t.power > 0) lanternShadows(s);
        LanternHalf even, odd;
        even.s = odd.s = &s;
        even.first = 0; odd.first = 1;
        const int cells = (t.across >> 3)*((t.down+7) >> 3);
        for (int i = 0; i < cells; ++i) {
            even.late[i] = even.moved[i] = odd.late[i] = odd.moved[i] = 0;
            asm volatile("" : : : "memory"); // o blob nao tem memset para o compilador chamar
        }
        if (t.all) lanternBounds(s,cells);
        lanternInside(t,cells);
        const bool dual = io && io->forkFrame(io->ctx,lightHalf,&odd);
        lightHalf(&even);
        if (dual) io->joinFrame(io->ctx);
        else lightHalf(&odd);
        // Um bloco apagado ainda passa uma vez pela conta para voltar a vinheta.
        t.stale = t.late = false;
        for (int i = 0; i < cells; ++i) {
            const bool late = even.late[i] | odd.late[i];
            t.busy[i] = t.inside[i] | late;
            t.late |= late;
            if (even.moved[i] | odd.moved[i]) t.moved[0][i] = t.moved[1][i] = 1;
        }
    }
    // Os atores recebem o mesmo facho pelo caminho de luz por vertice.
    Light& l = s.light[kLights-1];
    if (key.power > 0) {
        l.pos = key.origin; l.kind = SpotLight;
        l.direction = unit(key.ahead + Vec{0,0,t.pitch});
        l.outer = 1/root(1+t.outer*t.outer); l.inner = 1/root(1+t.inner*t.inner);
        l.invWidth = 1/(l.inner-l.outer);
        const float k = key.power*4.5f;
        l.r = k; l.g = k*0.88f; l.b = k*0.66f;
    }
}

/** Requer a troca de slot do quadro atual. Cada buffer lembra a grade que mostrou. */
static void lanternDamage(State& s, int strips) {
    Lantern& t = s.lantern;
    for (int j = 0; j < strips; ++j) t.touched[j] = 0;
    if (!s.view || !t.on) return;
    uint8_t* old = t.shown[s.slot];
    const int rows = s.cropY ? t.down : min(strips+1,t.down);
    uint64_t any = 0;
    for (int j = 0; j < rows; ++j) {
        const uint8_t* now = t.level + j*t.across;
        uint8_t* was = old + j*t.across;
        uint64_t bits = 0;
        const uint8_t* moved = t.moved[s.slot] + (j >> 3)*(t.across >> 3);
        for (int i = 0; i < t.across; i += 8) {
            if (!moved[i >> 3] || sameWords(now+i,was+i,8)) continue;
            for (int k = i; k < i+8; ++k) if (now[k] != was[k]) {
                was[k] = now[k];
                bits |= 1ull << min(k>>1,43);
                if (k && !(k&1)) bits |= 1ull << ((k>>1)-1);
            }
        }
        any |= bits;
        if (j < strips) t.touched[j] |= bits;
        if (j && j-1 < strips) t.touched[j-1] |= bits;
    }
    if (rows == t.down) for (auto& m : t.moved[s.slot]) {
        m = 0;
        asm volatile("" : : : "memory");
    }
    // Um alvo menor que o fundo nao compartilha as colunas da grade.
    if (any && (s.cropY || s.w != int(s.room->w)))
        for (int j = 0; j < strips; ++j) t.touched[j] = ~0ull;
}

/** Oito pixels de fundo. Depth recebe tambem a profundidade para o z-buffer. */
template<bool Depth>
static inline void lanternCell(const State& s, int cell, int row, int y, const uint8_t* from,
                               const uint16_t* far, uint32_t* px, uint16_t* out) {
    static constexpr uint8_t order[2][8] = {{0,4,1,5,0,4,1,5},{6,2,7,3,6,2,7,3}};
    const Lantern& t = s.lantern;
    const uint8_t* a = t.level + row*t.across + cell;
    const uint8_t* b = a + t.across;
    const int c0 = a[0], c1 = a[1], c2 = b[0], c3 = b[1];
    const auto put = [&](int x, uint16_t color) {
        if constexpr (Depth) px[x] = uint32_t(far[x]) << 16 | color;
        else out[x] = swap(color);
    };
    // Os niveis andam de oito em oito. Na transicao a tela inteira muda, sem tempo para o degrade.
    if ((c0 == c1 && c0 == c2 && c0 == c3) || s.fade < 256) {
        const uint16_t* tone = s.lut[c0 >> 3];
        if constexpr (!Depth) {
            using Pair = uint32_t __attribute__((may_alias));
            if (!(reinterpret_cast<uintptr_t>(out) & 3)) {
                for (int x = 0; x < 8; x += 2) {
                    const uint32_t v = tone[from[x]] | uint32_t(tone[from[x+1]]) << 16;
                    *reinterpret_cast<Pair*>(out+x) = (v >> 8 & 0x00ff00ffu) | (v & 0x00ff00ffu) << 8;
                }
                return;
            }
        }
        for (int x = 0; x < 8; ++x) put(x,tone[from[x]]);
        return;
    }
    const uint8_t* mix = order[y & 1];
    const int phase = y & 2; // desloca o padrao a cada duas linhas
    if (t.edge[row][cell>>6] >> (cell&63) & 1) {
        const int w = int(s.room->w), h = int(s.room->h), top = row*8;
        const uint16_t* up = s.depth + top*w + cell*8;
        const uint16_t* low = s.depth + min(top+8,h-1)*w + cell*8;
        const int right = min(8,w-1-cell*8);
        const int z[4] = {up[0],up[right],low[0],low[right]}, c[4] = {c0,c1,c2,c3};
        const int fy = y-top;
        for (int x = 0; x < 8; ++x) {
            const int here = far[x], width = (here >> 5)+24;
            // Pesos bilineares apenas nos cantos da mesma superficie.
            const int k[4] = {(8-x)*(8-fy)+1, x*(8-fy)+1, (8-x)*fy+1, x*fy+1};
            int sum = 0, total = 0, best = 0, gap = 1 << 30;
            for (int i = 0; i < 4; ++i) {
                const int d = z[i] > here ? z[i]-here : here-z[i];
                if (d < width) { sum += c[i]*k[i]; total += k[i]; }
                if (d < gap) { gap = d; best = c[i]; }
            }
            const int v = total ? sum/total : best;
            put(x,s.lut[(v + mix[(x+phase) & 7]) >> 3][from[x]]);
        }
        return;
    }
    const int fy = y & 7;
    int v = (c0*(8-fy) + c2*fy)*8;
    const int end = (c1*(8-fy) + c3*fy)*8, step = (end-v)/8;
    if constexpr (!Depth) {
        using Pair = uint32_t __attribute__((may_alias));
        if (!(reinterpret_cast<uintptr_t>(out) & 3)) {
            const int m0 = mix[phase], m1 = mix[phase+1], m2 = mix[phase^2], m3 = mix[(phase^2)+1];
            const auto two = [&](int x, int m, int n) {
                const uint32_t a = s.lut[((v >> 6)+m) >> 3][from[x]];
                const uint32_t b = s.lut[(((v+step) >> 6)+n) >> 3][from[x+1]];
                const uint32_t p = a | b << 16;
                *reinterpret_cast<Pair*>(out+x) = (p >> 8 & 0x00ff00ffu) | (p & 0x00ff00ffu) << 8;
                v += 2*step;
            };
            two(0,m0,m1); two(2,m2,m3); two(4,m0,m1); two(6,m2,m3);
            return;
        }
    }
    for (int x = 0; x < 8; ++x, v += step)
        put(x,s.lut[((v >> 6) + mix[(x+phase) & 7]) >> 3][from[x]]);
}

static void resetLantern(State& s) {
    Lantern& t = s.lantern;
    t.on = false;
    t.fresh = t.stale = true;
    t.late = false;
    t.slot = -1; t.bone = 0; t.night = 0; t.dim = 255; t.bodies = 0;
    t.strength = t.glowStrength = t.flash = t.glowRadius = 0;
    t.inner = 0.2f; t.outer = 0.6f; t.pitch = 0; t.falloff = 0.05f;
    t.offsetX = t.offsetZ = 0;
}

/** 0 objeto | osso << 8, 1 cone, 2 posicao no osso, 3 brilho proximo, 4 clarao, 5 penumbra. */
static uint32_t setLantern(State& s, int op, int value) {
    Lantern& t = s.lantern;
    const auto byte = [&](int shift) { return float(value >> shift & 255); };
    if (op == 0) {
        if (value >= 0 && ((value & 255) >= kObjects || (value >> 8) >= kBones)) return 0;
        t.slot = value < 0 ? -1 : value & 255;
        t.bone = value < 0 ? 0 : value >> 8;
    } else if (op == 1) { // forca, tangentes interna e externa em 1/128, alcance em decimetros
        const float in = byte(8)*(1.0f/128), out = byte(16)*(1.0f/128), reach = byte(24);
        if (!(in < out) || out > 1.4f || reach < 1) return 0;
        t.strength = byte(0)*(1.0f/255); t.inner = in; t.outer = out;
        t.falloff = 100/(reach*reach);
    } else if (op == 2) { // avanco e altura com sinal em cm, inclinacao em 1/128
        t.offsetX = float(int8_t(value))*0.01f; t.offsetZ = float(int8_t(value >> 8))*0.01f;
        t.pitch = float(int8_t(value >> 16))*(1.0f/128);
    } else if (op == 3) {
        t.glowStrength = byte(0)*(1.0f/255); t.glowRadius = byte(8)*0.05f;
    } else if (op == 4) {
        if (value < 0 || value > 255) return 0;
        t.flash = float(value)*(1.0f/255);
    } else {
        // Repetir o mesmo valor nao refaz a paleta nem a tela.
        if (value < 0 ? !t.on : t.on && t.night == (value & 255) && t.dim == (value >> 8 & 255)) return 1;
        t.on = value >= 0;
        if (t.on) { t.night = value & 255; t.dim = value >> 8 & 255; }
        s.fadeDone = -1; s.valid = 0;
        return 1;
    }
    t.stale = true;
    return 1;
}
