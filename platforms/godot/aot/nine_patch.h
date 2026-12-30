// Margins and tile periods belong to the source texture in Godot units.
// Convert to atlas texels only after choosing the segment. The S31 can use
// different scales for layout (Z) and texture storage (AZ).
uint16_t patchRows[SY];
struct PatchAxis {
    int start, end, left, right, offset, samples;
    float source, extent, leading, trailing, scale;

    void map(uint16_t *out, int low, int high, int mode) {
        float center = extent - leading - trailing;
        int span = right - left;
        int repeats = 1;
        if (mode == 2 && center > 0)
            repeats = hi(1, roundToInt(span / (Z * center)));
        float period = center * Z;
        for (int p = low; p < high; ++p) {
            float t;
            if (p < left)
                t = (p - start + .5f) * leading / (left - start);
            else if (p >= right)
                t = extent - (end - p - .5f) * trailing / (end - right);
            else if (mode == 1 && period > 0) {
                float d = p - left + .5f;
                t = leading + (d - int(d / period) * period) / Z;
            } else {
                // Keep pixel centers and the repeat phase integral until the
                // final division. A fused float multiply on RISC-V otherwise
                // selects the adjacent texel at some TILE_FIT boundaries.
                unsigned phase = (2u * (p - left) + 1) * unsigned(repeats);
                if (repeats > 1)
                    phase %= 2u * span;
                t = leading + (phase * center) / (2.f * span);
            }
            out[p] = offset + clamp(int((source + t) * scale), 0, samples - 1);
        }
    }
};
Rect mapPatch(int id, Rect r, Rect clip, const Image &im, int ax, int ay, int sw, int sh) {
    auto &v = nodes[id].v;
    V region = v[P_region_rect], pos = at(region, 0), size = at(region, 1);
    if (size.x == 0 && size.y == 0) {
        pos = vec();
        size = vec(im.w, im.h);
    }
    auto axis = [&](int i, int start, int end, int offset, int samples, float source, float extent, int dim) {
        int a = hi(0, v[P_patch_margin_left + i].num());
        int b = hi(0, v[P_patch_margin_right + i].num());
        int left = lo(end, start + width(a)), right = hi(left, end - width(b));
        return PatchAxis{start, end, left, right, offset, samples, source, extent,
                         float(a), float(b), float(samples) / dim};
    };
    auto x = axis(0, r.x, r.r, ax, sw, pos.x, size.x, im.w);
    auto y = axis(1, r.y, r.b, ay, sh, pos.y, size.y, im.h);
    x.map(textureColumns, clip.x, clip.r, v[P_axis_stretch_horizontal].num());
    y.map(patchRows, clip.y, clip.b, v[P_axis_stretch_vertical].num());
    if (truth(v[P_draw_center]) || x.right <= hi(x.left, clip.x))
        return {};
    return {hi(x.left, clip.x), y.left, x.right, y.right};
}
