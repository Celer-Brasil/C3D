// A Control rotates around pivot_offset + size * pivot_offset_ratio.
// Keep its unrotated layout rectangle. Rasterize the glyph coverage in
// destination space, including the outline and the offset of each shadow.
struct LabelPose {
    float x, y, c, s;

    void set(Rect box, V offset, V ratio, float angle) {
        x = box.x + offset.x * Z + ratio.x * (box.r - box.x);
        y = box.y + offset.y * Z + ratio.y * (box.b - box.y);
        // The stand-alone 2D image has no libm. Reduce to +/- pi/2.
        constexpr float pi = 3.14159265f;
        angle -= roundToInt(angle / (2*pi)) * (2*pi);
        float sign = 1;
        if (angle > pi/2) { angle = pi-angle; sign = -1; }
        if (angle < -pi/2) { angle = -pi-angle; sign = -1; }
        float a = angle * angle;
        s = angle * (1 - a*(1.f/6 - a*(1.f/120 - a*(1.f/5040 - a*(1.f/362880 - a/39916800)))));
        c = sign * (1 - a*(1.f/2 - a*(1.f/24 - a*(1.f/720 - a*(1.f/40320 - a/3628800)))));
    }
    bool changed(const LabelPose &p) const {
        return x != p.x || y != p.y || c != p.c || s != p.s;
    }
    Rect bounds(Rect r) const {
        if (!c && !s) return r;
        float w = (r.r - r.x) * .5f, h = (r.b - r.y) * .5f;
        float dx = r.x + w - x, dy = r.y + h - y;
        float cx = x + c*dx - s*dy, cy = y + s*dx + c*dy;
        float rx = __builtin_fabsf(c*w) + __builtin_fabsf(s*h);
        float ry = __builtin_fabsf(s*w) + __builtin_fabsf(c*h);
        return {roundToInt(cx-rx)-1, roundToInt(cy-ry)-1, roundToInt(cx+rx)+1, roundToInt(cy+ry)+1};
    }
    void draw(int l, int t, int w, int h, int offset, int paint) const {
        Rect box = bounds({l,t,l+w,t+h});
        paint = tintPaint(paint);
        int start = hi(box.x,dirty.x), end = lo(box.r,dirty.r);
        for (int j = hi(box.y,dirty.y); j < lo(box.b,dirty.b); ++j) {
            auto *row = screen->pixels + j * screen->stride;
            float dx = start + .5f - x, dy = j + .5f - y;
            float u = x - l + dx*c + dy*s, v = y - t - dx*s + dy*c;
            for (int i=start; i<end; ++i, u+=c, v-=s) {
                if (u<0 || u>=w || v<0 || v>=h) continue;
                int pos = 2*offset + int(v)*w + int(u);
                int alpha = (coverage[pos>>1] >> (4*(pos&1))) & 15;
                if (alpha) blend(row[i],paint,(alpha*(paint>>16)+7)/15);
            }
        }
    }
};
