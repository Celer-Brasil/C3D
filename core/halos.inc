// Halo aditivo da camada de atmosfera em câmeras fixas. Incluir no
// dano da malha para restaurar a posição anterior de cada framebuffer.
static void prepareHalos(State& s) {
    s.haloCount = 0;
    if (!s.view || !s.fade) return;
    for (int i=0; i<kObjects; ++i) {
        const auto& e=s.emitter[i];
        const int r=e.radius;
        if (!r || !e.rgb || s.object[i].mesh<0 || !s.slotVisible(i)) continue;
        const Vec p=toView(s,s.joint[i][0].o + Vec{0,0,e.height});
        if (!(p.z>kNear)) continue;
        const float u=s.w*.5f+p.x*s.zoom/p.z, v=middleY(s)-p.y*s.zoom/p.z;
        if (!(u>=-r && v>=-r && u<s.w+r && v<s.h+r)) continue;
        const int x=toInt(u), y=toInt(v);
        const int first=max(0,x-r)/tileWidth(s), last=min(s.w-1,x+r)/tileWidth(s);
        const uint64_t bits=(~0ull<<first) & (~0ull>>(63-last));
        for (int row=max(0,y-r)/kStrip; row<=min(s.h-1,y+r)/kStrip; ++row)
            s.batch[0].dirty[row] |= bits;
        // Tolerância para a superfície do próprio emissor.
        const int depth=toInt(kDepth/max(kNear,p.z-.32f));
        auto gain=[&](int shift) { return int(e.rgb>>shift&255)*s.fade>>8; };
        s.halos[s.haloCount++]={x,y,r,depth,gain(16),gain(8),gain(0)};
    }
}

static void paintHalos(const State& s, Work& w, int top, int bottom) {
    for (int i=0; i<s.haloCount; ++i) {
        const auto& h=s.halos[i];
        if (h.y+h.r<top || h.y-h.r>=bottom) continue;
        const int square=h.r*h.r, scale=1048576/square;
        for (int y=max(top,h.y-h.r); y<min(bottom,h.y+h.r+1); ++y) {
            const int span=square-(y-h.y)*(y-h.y);
            const int reach=toInt(root(float(span)));
            for (int x=max(0,h.x-reach); x<=min(s.w-1,h.x+reach); ++x) {
                uint32_t& p=w.px[y-top][x];
                if (int(p>>16)>h.depth) continue;
                const int d=(span-(x-h.x)*(x-h.x))*scale>>12;
                const int a=d*d;
                int red=min(31,int(p>>11&31)+(a*h.red>>19));
                int green=min(63,int(p>>5&63)+(a*h.green>>18));
                int blue=min(31,int(p&31)+(a*h.blue>>19));
                p=(p&0xffff0000u) | (red<<11) | (green<<5) | blue;
            }
        }
    }
}
