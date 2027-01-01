#pragma once
#include "../ordered.h"

namespace c3d::ordered {
// A translated surface with immutable colors. Rebuild after changing any
// vertex, edge or color. Capacity overflow keeps the regular ribbon path.
// Surface provides edge[rows+1] and strip[rows] of PreparedRibbon.
// The same surface and cache must stay alive and unchanged until both
// raster workers finish. Line pointers refer to runs inside this object.
template<unsigned Height, unsigned Runs>
struct RibbonCache {
    RibbonCache() = default;
    RibbonCache(const RibbonCache&) = delete;
    RibbonCache& operator=(const RibbonCache&) = delete;
    Prim::Line lines[Height];
    Prim::Run runs[Runs];
    bool ready = false;
    template<class Surface>
    bool prepare(const Surface& s) {
        ready = false;
        unsigned next = 0, y = 0;
        for (const auto& strip : s.strip) {
            const auto& col = strip.row;
            constexpr int n = sizeof(col)/sizeof(col[0])-1;
            int j = int(&strip-s.strip);
            const int h = s.edge[j+1]-s.edge[j];
            if (h < 0 || unsigned(h) > Height-y) return false;
            if (!h) continue;
            const int step = 65536/h;
            for (int k=0; k<h; ++k,++y) {
                const int t=k*step+step/2;
                auto edge=[t](int a,int b){return a+(((b-a)*t+32768)>>16);};
                unsigned first=next;
                auto emit=[&](int x, uint16_t color) {
                    if (next!=first && runs[next-1].color==color) return true;
                    if (next==Runs) return false;
                    runs[next++]={int16_t(x),color};
                    return true;
                };
                int x=edge(col[0].upper,col[0].lower);
                for (int i=0;i<n;++i) {
                    int mid=edge(col[i+1].upper,col[i].lower);
                    int end=edge(col[i+1].upper,col[i+1].lower);
                    if (x<mid && !emit(x,col[i].a)) return false;
                    if (mid<end && !emit(mid,col[i].b)) return false;
                    x=end;
                }
                if (next==Runs) return false;
                lines[y]={runs+first,next-first};
                runs[next++]={int16_t(x),0};
            }
        }
        ready=true;
        return true;
    }
    template<class Surface>
    void draw(const Surface& s, Geometry& g, int dx, int dy) const {
        for (const auto& strip : s.strip) {
            int j=int(&strip-s.strip);
            unsigned before=g.count;
            g.ribbonRef(dy+s.edge[j],dy+s.edge[j+1],strip,dx);
            if (!ready || before==g.count) continue;
            Prim& p=g.prims[before];
            p.kind=Prim::Cached;
            p.x[2]=int16_t(dx);
            p.lines=lines+(s.edge[j]-s.edge[0]);
        }
    }
};
}
