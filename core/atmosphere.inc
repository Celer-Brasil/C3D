// A camada de clima usa coordenadas de tela, depois do z-buffer e antes da
// interface. O passo de jogo fornece os tempos, inclusive ao redesenhar dt=0.
static_assert(kStrip == 4);
static uint64_t skyMask(int left, int right) {
    left = max(0,left);
    right = min(512,right);
    if (left >= right) return 0;
    // S31 opera em 32 bits. Um deslocamento de 64 pode chamar libgcc.
    auto part = [](int first, int last) -> uint32_t {
        if (last < 0 || first > 31) return 0;
        return (~0u << max(0,first)) & (~0u >> (31-min(31,last)));
    };
    int x = left/8, y = (right-1)/8;
    return uint64_t(part(x-32,y-32))<<32 | part(x,y);
}

static void markSky(Atmosphere& a, int x, int y, int len, uint16_t color) {
    if (unsigned(y) >= 300 || x >= 512 || x+len <= 0 || a.count >= 1024) return;
    const int row = y/4;
    const int end = min(x+len,512);
    x = max(0,x);
    a.marks[a.count] = {int16_t(x),int16_t(y&3),int16_t(end),int16_t(a.head[row]),color};
    a.head[row] = a.count++;
    a.mask[row] |= skyMask(x,end);
}

// Contornos de suporte da malha em duas alturas. A sombra acompanha o sol
// e o reflexo espelha cada amostra em torno da linha d'agua do casco.
static void surfaces(State& s) {
    auto& a = s.weather;
    int count = 1024;
    const int phase = toInt(a.clock * 1638.4f);
    const Vec cast{-.57f-.32f*cosine(phase), 1.26f*sine(phase+7400), 0};
    for (int i=0; i<a.layers; ++i) {
        const auto& layer = a.profiles[i];
        const int id = layer.slot;
        if (!s.slotVisible(id) || s.object[id].mesh < 0) continue;
        const auto& joint = s.joint[id][0];
        const float level = a.ground + (layer.water ? joint.o.z-s.object[id].pos.z : 0);
        int last=i;
        while (last+1<a.layers && a.profiles[last+1].slot==id) ++last;
        // Limite conservador da projecao (inclui a haste inclinada,
        // a distorcao de ate 10 px e o comprimento maximo da sombra).
        const float radius=s.pack->mesh[s.object[id].mesh].radius*s.object[id].worldScale;
        const float reach=2.1f*(radius+size(joint.o.z-level));
        const Vec cam=toView(s,joint.o);
        if (cam.z+reach<kNear || (cam.z>reach &&
                (size(cam.x)>reach+267*(cam.z+reach)/s.zoom ||
                 size(cam.y)>reach+(151+size(middleY(s)-150))*(cam.z+reach)/s.zoom))) {
            i=last;
            continue;
        }
        // Suporte em oito direcoes, acumulado para o objeto inteiro.
        // Uma unica sombra por pixel mesmo sob mastro, vela e casco.
        struct Outline {
            int x[8],y[8],score[8];
            void add(int u, int v) {
                const int d[8]={u,u+v,v,v-u,-u,-u-v,-v,u-v};
                for (int k=0;k<8;++k) if (d[k]>score[k]) {
                    score[k]=d[k]; x[k]=u; y[k]=v;
                }
            }
        } shapes[2];
        for (auto& o : shapes) for (int& k : o.score) k=-8192;
        for (int n=i; n<=last; ++n) {
            for (Vec point : a.profiles[n].point) {
                Vec src=place(joint,point);
                const float h=max(0.f,src.z-level);
                for (int mirror=0;mirror<=layer.water;++mirror) {
                    Vec q=mirror ? src : src + cast*h;
                    q.z=mirror ? level-h : level;
                    Projected p;
                    project(s,p,toView(s,q));
                    if (p.deep>=kNear)
                        shapes[mirror].add(toInt(clamp(p.x,-2048.f,2048.f)),toInt(clamp(p.y,-2048.f,2048.f)));
                }
            }
        }
        i=last;
        for (int mirror=layer.water; mirror>=0; --mirror) {
            auto& outline=shapes[mirror];
            const auto* x=outline.x;
            const auto* y=outline.y;
            int top=-outline.score[6], bottom=outline.score[2];
            const int split=(top+bottom)/2;
            if (top>=300 || bottom<=0) continue;
            // Os extremos de cada fatia formam uma faixa por linha.
            top=max(0,top); bottom=min(300,bottom);
            for (int r=top; r<bottom; ++r) a.edges[r] = {512,0};
            for (int j=0; j<8; ++j) {
                int l=j, r=(j+1)&7;
                if (y[l]>y[r]) { l=r; r=j; }
                const int start=max(top,y[l]), end=min(bottom,y[r]);
                if (start>=end) continue;
                const int dx=(x[r]-x[l])*256/(y[r]-y[l]);
                int u=x[l]*256 + dx*(start-y[l]) + dx/2;
                for (int v=start; v<end; ++v, u+=dx) {
                    auto& e=a.edges[v];
                    e.lo=min(int(e.lo),u>>8);
                    e.hi=max(int(e.hi),u>>8);
                }
            }
            int left=512, right=0;
            for (int v=top; v<bottom; ++v) {
                if (!(v&3) && v>top) {
                    a.mask[(v>>2)-1] |= skyMask(left,right);
                    left=512; right=0;
                }
                int l=a.edges[v].lo, r=a.edges[v].hi;
                if (mirror) {
                    const float wave=sine(v*4700+phase*18)+sine(v*13300-phase*40);
                    const int shift=toInt(wave*(2+3*a.rain));
                    if (wave>.95f) continue;
                    l+=shift; r+=shift;
                }
                l=max(0,l); r=min(512,r);
                if (l>=r || count>=2048) continue;
                int row=v>>2;
                a.marks[count]={int16_t(l),int16_t(v&3),int16_t(r),int16_t(a.surface[row]),
                                uint16_t(mirror ? (v<split ? layer.color : a.profiles[last].color) | 1 : 0)};
                a.surface[row]=count++;
                left=min(left,l); right=max(right,r);
            }
            a.mask[(bottom-1)>>2] |= skyMask(left,right);
        }
    }
}

// O circulo de perigo e a descarga usam o mesmo ponto 3D do jogo. O
// anel interno fecha enquanto o externo continua delimitando os 2 m.
static void warn(Atmosphere& a, const State& s) {
    int lastX=0,lastY=0;
    bool previous=false;
    for (int i=0;i<=48;++i) {
        int angle=i*65536/48;
        Projected p;
        project(s,p,toView(s,a.target+Vec{cosine(angle)*2,sine(angle)*2,0}));
        if (p.deep<kNear) { previous=false; continue; }
        const int x=toInt(clamp(p.x,-1024.f,1536.f)), y=toInt(clamp(p.y,-1024.f,1324.f));
        if (previous && i%4 != 0) {
            const int dx=x-lastX, dy=y-lastY;
            const int n=min(48,max(max(dx,-dx),max(dy,-dy)));
            for (int j=0;j<n;++j) {
                const int u=lastX+dx*j/n, v=lastY+dy*j/n;
                markSky(a,u-1,v,3,0xfa41);
                if (max(dx,-dx)>max(dy,-dy)) markSky(a,u-1,v+1,3,0xfd64);
            }
        }
        lastX=x; lastY=y; previous=true;
        const float r=3+24*a.warning;
        markSky(a,a.boltX+toInt(cosine(angle)*r),a.boltY+toInt(sine(angle)*r),2,0xff69);
    }
}

static void prepareSky(State& s) {
    auto& a = s.weather;
    a.count = 0;
    for (int i=0; i<75; ++i) { a.surface[i] = a.head[i] = -1; a.mask[i] = 0; }
    surfaces(s);
    auto glow = [&](int x, int y, int radius) {
        const auto span = skyMask(x-radius,x+radius+1);
        for (int i=max(0,(y-radius)/4); i<=min(74,(y+radius)/4); ++i) a.mask[i] |= span;
    };
    Projected pos;
    project(s,pos,toView(s,s.object[a.lamp].pos));
    a.x = pos.deep >= kNear ? toInt(pos.x) : -200;
    a.y = pos.deep >= kNear ? toInt(pos.y)-11 : -200;
    if (a.clock > 6 && a.clock < 26 && a.x > -60 && a.x < 572 && a.y > -60 && a.y < 360) {
        glow(a.x,a.y,32);
        for (int i=-2;i<=2;++i) markSky(a,a.x-2,a.y+i,5,0xff73);
        for (int i=0;i<9;++i) {
            const int age = toInt((a.clock+.37f*i)*100)%140;
            const int x = a.x+toInt(sine(41722*i+334*age)*(4+1.5f*i));
            markSky(a,x,a.y-age/6,2,0xfdc7);
        }
    }
    if (a.aimed && (a.warning>0 || a.strike<.65f)) {
        project(s,pos,toView(s,a.target));
        a.boltX=toInt(clamp(pos.x,-1024.f,1536.f));
        a.boltY=toInt(clamp(pos.y,-1024.f,1324.f));
        if (pos.deep<kNear) a.boltY=-512;
        if (a.warning>0) warn(a,s);
    }
    if (a.strike < .65f && a.strike >= 0 && (!a.aimed || (a.boltY>=-80 && a.boltY<380))) {
        const int n = int((a.clock-a.strike+40)*2+.5f)%80;
        if (!a.aimed) a.boltX = 90+(n*137%664)/2;
        if (!a.aimed) a.boltY = 135+(n*73%176)/2;
        if (a.strike < .32f) glow(a.boltX,a.boltY,52);
        if (a.strike < .24f) {
            int x = a.boltX;
            for (int y=a.boltY;y>=0; y-=16) {
                const int dx = toInt(18*sine((a.boltY-y)*5280+a.boltX*20861));
                for (int k=0;k<16;++k) {
                    int u = x+dx*k/16;
                    markSky(a,u-1,y-k,3,0xffff);
                    markSky(a,u-3,y-k,7,0x957f);
                    if ((y/16)%4==1) markSky(a,x-k*2,y+k,2,0xb6ff);
                }
                x += dx;
            }
        }
        for (int k=0;k<22;++k) {
            const int x = a.boltX+toInt(sine(k*25033)*55*a.strike);
            const int y = a.boltY+toInt((180*a.strike-42-(k*41%160)*.5f)*a.strike);
            markSky(a,x,y,2,0xefff);
        }
    }
    // Trajetorias deterministas no espaco do emissor. Ao completar uma
    // volta, trocar a coluna para evitar fileiras visiveis de chuva.
    if (a.rain > .15f && a.amount > 0) {
        int fall = int(a.clock * a.speed * .5f);
        int total = min(150,int(a.amount*min(1.f,a.rain)));
        for (int i=0;i<total;++i) {
            const unsigned d = fall + (i*137)%300;
            const int y = d%300;
            uint32_t id = uint32_t(i*1957 + d/300)*2654435761u;
            id ^= id>>16; id *= 0x85ebca6bu;
            const int x = ((id>>23)+toInt(y*a.slope))&511;
            if (y>286) {
                markSky(a,x-2,y,5,0x9f1f);
                markSky(a,x+2,y-2,1,0xadff);
            } else {
                for (int k=0;k<5;++k) markSky(a,x+floorInt(k*a.slope+.5f),y+k,1,a.color);
            }
        }
    }
}

static void lightTable(Work& w, int shade) {
    const int dusk = min(shade,12-shade);
    const int r = 256-16*shade+13*dusk, g = 256-13*shade-2*dusk, b = 256-6*shade-10*dusk;
    for (int i=0;i<32;++i) {
        w.sunR[i] = ((i*r+21*shade+128)>>8)<<11;
        w.sunB[i] = (i*b+65*shade+128)>>8;
    }
    for (int i=0;i<64;++i) w.sunG[i] = ((i*g+32*shade+128)>>8)<<5;
    if (!w.lightFaces) {
        for (int i=0;i<32;++i) {
            w.pairR[i] = uint32_t(swap(w.sunR[i])) * 65537u;
            w.pairB[i] = uint32_t(swap(w.sunB[i])) * 65537u;
        }
        for (int i=0;i<64;++i) w.pairG[i] = uint32_t(swap(w.sunG[i])) * 65537u;
    }
    w.grade = shade;
}

static inline uint16_t sun(const Work& w, uint16_t p) {
    return w.sunR[p>>11] | w.sunG[p>>5&63] | w.sunB[p&31];
}

// Aplicar sobre o fundo antes de pintar os atores. Manter os 16 bits de Z.
static void paintSurface(const Atmosphere& a, Work& w, int strip) {
    for (int i=a.surface[strip]; i>=0; i=a.marks[i].next) {
        const auto& m=a.marks[i];
        auto* px=w.px[m.y];
        if (m.color) {
            const uint32_t tint=(w.lightFaces ? sun(w,m.color) : m.color);
            for (int u=m.x; u<m.end; ++u) {
                uint32_t c=px[u];
                px[u]=(c&0xffff0000u) | (((c&0xf7de)+(tint&0xf7de))>>1);
            }
        } else {
            for (int u=m.x; u<m.end; ++u) {
                uint32_t c=px[u];
                px[u]=(c&0xffff0000u) | (((c&0xf7de)>>1) + ((c&0xe79c)>>2));
            }
        }
    }
}

static void halo(Work& w, int row, int x, int y, int radius, int strength, bool blue) {
    int dy = row*4-y;
    if (dy < -radius-3 || dy>radius || strength <= 0) return;
    for (int k=0;k<4;++k,++dy) {
        const int square = radius*radius-dy*dy;
        if (square<=0) continue;
        const int reach=toInt(root(float(square)));
        const int end=min(x+reach,511);
        for (int u=max(0,x-reach);u<=end;++u) {
            const int v = (square-(u-x)*(u-x))*strength >> 12;
            uint32_t& px=w.px[k][u];
            const int r = min(31,int(px>>11&31)+(blue ? v/2 : v));
            const int g = min(63,int(px>>5&63)+v);
            const int b = min(31,int(px&31)+(blue ? v : v/6));
            px = r<<11 | g<<5 | b;
        }
    }
}

static void illuminate(const State& s, Work& w, int row, uint64_t mask) {
    const auto& a = s.weather;
    const int grade = a.grade[s.slot][row];
    if (grade && !a.flat) {
        if (w.grade != grade) lightTable(w,grade);
        for (uint64_t left=mask;left;) {
            const int start = __builtin_ctzll(left);
            const uint64_t rest = ~(left>>start);
            const int end = rest ? start+__builtin_ctzll(rest) : 64;
            for (int k=0;k<4;++k) {
                auto* line = w.px[k];
                for (int i=start*8;i<end*8;++i) {
                    const uint16_t p = uint16_t(line[i]);
                    line[i] = sun(w,p);
                }
            }
            left = end==64 ? 0 : (left>>end)<<end;
        }
    }
    if (a.clock > 6 && a.clock < 26) halo(w,row,a.x,a.y,32,grade*4,false);
    if (a.strike >= 0 && a.strike < .32f) halo(w,row,a.boltX,a.boltY,52,int(52-162*a.strike),true);
    for (int i=a.head[row];i>=0;i=a.marks[i].next) {
        const auto& m = a.marks[i];
        for (int x=m.x;x<m.end;++x) w.px[m.y][x] = m.color;
    }
}

// Aplicar a tabela de luz diretamente na ampliacao 2x. Somente os blocos
// com luz local ou particulas precisam ser compostos em Work antes da copia.
static void expandLit(const Work& w, const uint32_t* src, uint16_t* out, int stride, int start, int end, uint64_t fx) {
    using Pair = uint32_t __attribute__((may_alias));
    auto* line = reinterpret_cast<Pair*>(out);
    auto* next = reinterpret_cast<Pair*>(out+stride);
    if (!fx) {
        for (int x=start; x<end; x+=8) {
            uint32_t p[8];
            #pragma GCC unroll 4
            for (int i=0;i<8;++i) {
                const uint16_t c = src[x+i];
                p[i] = w.pairR[c>>11] | w.pairG[c>>5&63] | w.pairB[c&31];
            }
            for (int i=0;i<8;++i) line[x+i]=p[i];
            for (int i=0;i<8;++i) next[x+i]=p[i];
        }
        return;
    }
    for (int x=start; x<end; x+=8) {
        const uint32_t word = x<256 ? uint32_t(fx) : uint32_t(fx>>32);
        uint32_t p[8];
        if ((word>>(x/8&31))&1u) {
            for (int i=0;i<8;++i) {
                const uint32_t c = uint16_t(src[x+i]);
                const uint32_t sw = ((c & 0xffu) << 8) | (c >> 8);
                p[i] = sw | (sw << 16);
            }
        } else {
            #pragma GCC unroll 4
            for (int i=0;i<8;++i) {
                const uint16_t c = src[x+i];
                p[i] = w.pairR[c>>11] | w.pairG[c>>5&63] | w.pairB[c&31];
            }
        }
        for (int i=0;i<8;++i) line[x+i]=p[i];
        for (int i=0;i<8;++i) next[x+i]=p[i];
    }
}
