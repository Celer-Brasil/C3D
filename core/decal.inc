// Project Godot's local XZ texture onto the nearest opaque surface. The
// inverse half-axes already include the dimensions of the authored box.
static void prepareDecals(State& s) {
    for (int i=0; i<s.decalCount; ++i) {
        auto& d = s.decals[i];
        d.center = toView(s,d.origin);
        Vec extent[3];
        for (int k=0; k<3; ++k) {
            Vec a = d.axis[k];
            d.view[k] = {dot(a,s.right), dot(a,s.up), dot(a,s.fwd)};
            extent[k] = d.view[k] * (1.0f/dot(a,a));
        }
        d.left=s.w; d.right=0; d.top=s.h; d.end=0;
        for (int corner=0; corner<8; ++corner) {
            Vec p=d.center;
            for (int k=0; k<3; ++k) p=p+extent[k]*((corner>>k & 1) ? 1.f : -1.f);
            // Clamping vertices to the near plane also bounds edge crossings.
            float scale=s.zoom/upper(p.z,kNear);
            float x=lower(float(s.w),upper(0.f,.5f*s.w+p.x*scale));
            float y=lower(float(s.h),upper(0.f,.5f*s.h-p.y*scale));
            d.left=min(d.left,floorInt(x)); d.right=max(d.right,ceilInt(x));
            d.top=min(d.top,floorInt(y)); d.end=max(d.end,ceilInt(y));
        }
    }
}

static void paintDecals(const State& s, Work& work, int top, int end) {
    const float invZoom=1.f/s.zoom;
    for (int i=0; i<s.decalCount; ++i) {
        const auto& d=s.decals[i];
        for (int y=max(top,d.top); y<min(end,d.end); ++y) {
            auto* row=work.px[y-top];
            const float v=(.5f*s.h-y-.5f)*invZoom;
            for (int x=d.left; x<d.right; ++x) {
                const unsigned z=row[x]>>16;
                if (!z || !(s.layers[work.receiver[y-top][x]] & d.mask)) continue;
                const float depth=kDepth/float(z);
                const float u=(x+.5f-.5f*s.w)*invZoom;
                const Vec point=Vec{u*depth,v*depth,depth}-d.center;
                const float tx=dot(point,d.view[0]), ty=dot(point,d.view[2]);
                const float h=dot(point,d.view[1]);
                if (!(tx>=-1 && tx<1 && ty>=-1 && ty<1 && h>=-1 && h<=1)) continue;
                const int sx=min(15,toInt((tx+1)*8)), sy=min(15,toInt((ty+1)*8));
                const uint32_t texel=d.pixels[sy*16+sx];
                const unsigned falloff=d.fade[(h<0 ? 0 : 33)+toInt((h<0 ? -h : h)*32+.5f)];
                const unsigned alpha=((texel&255)*falloff+1023)>>11;
                if (!alpha) continue;
                const unsigned color=(texel>>16 & 0xf800) | (texel>>13 & 0x07e0) | (texel>>11 & 31);
                constexpr uint32_t mask=0x07e0f81f;
                uint32_t src=(color | (color<<16)) & mask;
                uint32_t dst=uint16_t(row[x]);
                dst=(dst | (dst<<16)) & mask;
                uint32_t rgb=((src*alpha+dst*(32-alpha))>>5) & mask;
                row[x]=(z<<16) | uint16_t(rgb | (rgb>>16));
            }
        }
    }
}
