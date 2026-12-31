// Project into the same viewport used for the opaque strip pass. Only worlds
// with depth-tested overlays retain the low resolution depth plane.
extern "C" bool projectOverlay(float, float, float, float *);
extern "C" float overlayFocal();
extern "C" float overlayDistance(float, float, float);
extern "C" float overlaySurface(int, int);

float overlayFade(const Overlay &o, V p) {
    if (!o.begin && !o.end) return 1;
    float d = overlayDistance(p.x,p.y,p.z), a = 1;
    if (o.begin) {
        if (d < o.begin-o.nearMargin) return 0;
        if (o.nearMargin && d < o.begin+o.nearMargin)
            a = .5f + .5f*(d-o.begin)/o.nearMargin;
    }
    if (o.end) {
        if (d >= o.end+o.farMargin) return 0;
        if (o.farMargin && d > o.end-o.farMargin)
            a *= .5f + .5f*(o.end-d)/o.farMargin;
    }
    return a;
}

#if WITH_BILLBOARDS
extern "C" void drawBillboards(uint16_t *pixels) {
    constexpr int scale = BILLBOARD_SCALE, w = SX/scale, h = SY/scale;
    int stride = scale == 1 ? screen->stride : w;
    for (int id=1; id<=high; ++id) {
        const auto &n = nodes[id];
        if (!n.inside || !billboardIndex[n.def]) continue;
        int parent = id;
        while (parent && truth(nodes[parent].v[P_visible]) && !nodes[parent].queued)
            parent = nodes[parent].parent;
        if (parent) continue;
        const auto &b = billboards[billboardIndex[n.def]-1];
        V p = transformAt(id,true);
        float pos[3];
        if (!projectOverlay(p.x,p.y,p.z,pos)) continue;
        float opacity = overlayFade(b.overlay,p)*(1.f-n.v[P_transparency].real());
        if (opacity <= 0) continue;
        if (opacity > 1) opacity = 1;
        float unit = pos[2]*basisScale(p)/scale, z = overlayFocal()/pos[2];
        float width = b.w*unit, height = b.h*unit;
        float l = pos[0]/scale-width*.5f, t = pos[1]/scale-height*.5f;
        if (width <= 0 || height <= 0 || l >= w || t >= h || l+width <= 0 || t+height <= 0) continue;
        const auto *tex = billboardTex[b.tile];
        int x0 = l < 0 ? 0 : int(l), y0 = t < 0 ? 0 : int(t);
        int x1 = l+width >= w ? w : int(l+width)+1;
        int y1 = t+height >= h ? h : int(t+height)+1;
        for (int y=y0; y<y1; ++y) {
            float v = (y+.5f-t)*(16.f/height);
            if (v < 0 || v >= 16) continue;
            for (int x=x0; x<x1; ++x) {
                float u = (x+.5f-l)*(16.f/width);
                if (u < 0 || u >= 16) continue;
                unsigned color = tex[16*int(v)+int(u)];
                float a = (color>>16)*opacity;
                if (a < .5f) continue;
                if (b.overlay.depth) {
                    float gap = overlaySurface(x*scale,y*scale)-z;
                    if (gap < 0) continue;
                    if (gap < b.fade) a *= gap/b.fade;
                }
                int alpha = roundToInt(a);
                if (!alpha) continue;
                auto &out = pixels[y*stride+x];
                if (!b.add) blend(out,color,alpha);
                else {
                    int old = pixel(out);
                    int r = lo(31,(old>>11)+(((color>>11)&31)*alpha>>5));
                    int g = lo(63,((old>>5)&63)+(((color>>5)&63)*alpha>>5));
                    int b = lo(31,(old&31)+((color&31)*alpha>>5));
                    out = pixel((r<<11)|(g<<5)|b);
                }
            }
        }
    }
}
#endif
