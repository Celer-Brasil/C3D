// Drawing bounds may extend outside the Control in KEEP modes. The original
// Control rect still governs input, child positioning and clipping.
enum TextureFit { SCALE, TILE, KEEP, CENTER, ASPECT, ASPECT_CENTER, COVER };
Rect textureBounds(const Item &item) {
    Rect r = item.box;
    const auto &im = images[item.image];
    int mode = item.texture & 7;
    int w = r.r - r.x, h = r.b - r.y;
    if (mode < KEEP || mode >= COVER || w <= 0 || h <= 0)
        return r;
    int dw = width(im.w), dh = width(im.h);
    if (mode == ASPECT || mode == ASPECT_CENTER) {
        // Godot truncates the secondary dimension for aspect-fit.
        dw = lo(w, int(float(h) * im.w / im.h));
        dh = lo(h, int(float(w) * im.h / im.w));
    }
    if (mode == CENTER || mode == ASPECT_CENTER) {
        r.x += (w - dw) / 2;
        r.y += (h - dh) / 2;
    }
    return {r.x, r.y, r.x + dw, r.y + dh};
}

// Sample at pixel centers, relative to the unclipped rectangle. Keep both
// axes independent of the dirty region so partial and full redraws agree.
struct TextureAxis {
    int origin, span, samples, tile;
    bool flip;
    float extent;
    float coordinate(int p) const {
        int q = flip ? span - 1 - (p - origin) : p - origin;
        if (tile)
            q %= tile;
        float t = q + .5f;
        // COVER crops equally on both edges, including fractional texels.
        if (!tile)
            t += (extent - span) * .5f;
        return t * samples / (tile ? tile : extent);
    }
    int texel(int p) const {
        return clamp(int(coordinate(p)), 0, samples - 1);
    }
};
#if WITH_LINEAR_RECTS
struct TexturePair {
    uint16_t first, second;
    uint8_t weight;
};
TexturePair linearColumns[SX];
// Store opacity in the gap between blue and red. Keep the two decoded
// source lines out of the task stack, and invalidate them on every draw.
struct FilterLine {
    uint32_t taps[AW];
    bool opaque;
};
FilterLine filterLines[2];
#if WITH_SPACE && defined(CELER_APP_JOBS_V1)
// Cap the extra cache at 4 KiB. Both jobs read the same column map but
// decode independently, writing disjoint rows in the retained framebuffer.
constexpr bool splitFilter = sizeof(filterLines) <= 4096;
#endif
TexturePair linearPair(const TextureAxis &axis, int p, int offset) {
    int fixed = roundToInt(axis.coordinate(p) * 32) - 16;
    int n = axis.samples;
    if (axis.tile)
        fixed = (fixed + n * 32) % (n * 32);
    else
        fixed = clamp(fixed, 0, (n - 1) * 32);
    int first = fixed >> 5;
    int second = first + 1 < n ? first + 1 : (axis.tile ? 0 : first);
    return {uint16_t(offset + first), uint16_t(offset + second), uint8_t(fixed & 31)};
}
// Each lane has five spare bits. Even green at full intensity fits
// after weighting and rounding. Both inputs are in native byte order.
inline uint32_t filterLanes(uint32_t a, uint32_t b, unsigned weight) {
    constexpr unsigned half = (1u + (1u << 11) + (1u << 21)) * 16;
    return (((a << 5) + (b - a) * weight + half) >> 5) & blendMask;
}
#endif
#if WITH_NINE_PATCH
#include "nine_patch.h"
#endif
#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__) && WITH_MODULATION
__attribute__((optimize("O3")))
#endif
void textureRect(const Item &item, int id) {
    Rect r = textureBounds(item);
    int left = hi(r.x, dirty.x), right = lo(r.r, dirty.r);
    int top = hi(r.y, dirty.y), bottom = lo(r.b, dirty.b);
    if (left >= right || top >= bottom)
        return;
    auto &im = images[item.image];
#if WITH_SPACE
#ifdef WITH_ATLAS_ALPHA
    const auto *colors = palette + item.image * 16;
#else
    const auto *colors = palette;
#endif
#endif
#if WITH_MODULATION
    // Stretching a small image can reuse a texel thousands of times. Cache
    // both the alpha transfer and the entire 3D palette for this draw.
    uint8_t weights[33];
    for (int i = 0; i <= 32; ++i)
        weights[i] = (i * (item.tint >> 24) + 127) / 255;
#if WITH_SPACE
    uint16_t inks[16];
    for (int i = 0; i < 16 && i < int(sizeof palette / sizeof *palette); ++i)
        inks[i] = tintPaint(colors[i]);
#else
    uint16_t white = tintPaint(0xffff);
#endif
#endif
    int ax = clamp(roundToInt(im.x * AZ), 0, AW - 1);
    int ay = clamp(roundToInt(im.y * AZ), 0, AH - 1);
    int sw = clamp(roundToInt(im.w * AZ), 1, AW - ax);
    int sh = clamp(roundToInt(im.h * AZ), 1, AH - ay);
    int w = r.r - r.x, h = r.b - r.y;
    int mode = item.texture & 7;
    float dw = w, dh = h;
    if (mode == COVER) {
        float scale = dw / im.w > dh / im.h ? dw / im.w : dh / im.h;
        dw = scale * im.w;
        dh = scale * im.h;
    }
    TextureAxis u{r.x, w, sw, mode == TILE ? hi(1, width(im.w)) : 0, bool(item.texture & 8), dw};
    TextureAxis v{r.y, h, sh, mode == TILE ? hi(1, width(im.h)) : 0, bool(item.texture & 16), dh};
#if WITH_LINEAR_RECTS
    if (linearRects[item.def] && (dw != sw || dh != sh)) {
        // Composite each tap against the same background before interpolation.
        // This keeps transparent atlas keys out of the filtered colors.
#if WITH_SPACE
        uint32_t swatches[16];
#if WITH_MODULATION
        const auto *shades = inks;
#else
        const auto *shades = colors;
#endif
        for (int i = 1; i < 16 && i < int(sizeof palette / sizeof *palette); ++i)
            swatches[i] = lanes(shades[i]);
#endif
        auto sample = [&](int k, unsigned opacity) -> uint32_t {
#if WITH_SPACE
            int code = (atlas[k >> 1] >> ((k & 1) * 4)) & 15;
            if (!code)
                return 0u;
            auto ink = swatches[code];
#else
            auto color = pixel(atlas[k]);
            if (color == KEY)
                return 0u;
#if WITH_MODULATION
            color = tintPaint(color);
#endif
            auto ink = lanes(color);
#endif
#if WITH_MODULATION
            opacity = weights[opacity];
#endif
            return ink | (opacity << 5);
        };
        int from = ax + sw, to = ax;
        for (int x = left; x < right; ++x) {
            auto a = linearColumns[x] = linearPair(u, x, ax);
            from = lo(from, lo(a.first, a.second));
            to = hi(to, hi(a.first, a.second));
        }
        auto drawRows = [&](int begin, int end, FilterLine *lines) {
            int tags[2] = {-1, -1};
            auto loadLine = [&](int slot, int t) {
                auto &line = lines[slot];
                if (tags[slot] == t)
                    return;
                tags[slot] = t;
                uint32_t mask = ~0u;
#ifdef WITH_ATLAS_ALPHA
                const auto &m = textureMasks[item.image];
                int count = unsigned(t - m.y) < unsigned(m.h) ? m.w : 0;
                int start = m.offset + (t - m.y) * m.dy;
#endif
                for (int x = from; x <= to; ++x) {
                    unsigned opacity = 32;
#ifdef WITH_ATLAS_ALPHA
                    if (unsigned(x - m.x) < unsigned(count))
                        opacity = coverage[start + (x - m.x) * m.dx];
#endif
                    line.taps[x] = sample(t * AW + x, opacity);
                    mask &= line.taps[x];
                }
                line.opaque = mask & (32u << 5);
            };
            for (int y = begin; y < end; ++y) {
                auto *row = screen->pixels + y * screen->stride;
                auto b = linearPair(v, y, ay);
                // Keep the line shared with the preceding pair, also for flips
                // and tiles with odd heights.
                int i = tags[1] == b.first || tags[0] == b.second;
                int j = b.first == b.second ? i : 1 - i;
                loadLine(i, b.first);
                loadLine(j, b.second);
                auto &upper = lines[i];
                auto &lower = lines[j];
                bool opaque = upper.opaque && lower.opaque;
                for (int x = left; x < right; ++x) {
                    auto a = linearColumns[x];
                    auto tl = upper.taps[a.first], tr = upper.taps[a.second];
                    auto bl = lower.taps[a.first], br = lower.taps[a.second];
                    // Flat areas of translucent controls need only one composite.
                    // Keep the same rounding as the filter, even for a tinted mask.
                    if (tl == tr && tl == bl && tl == br) {
                        unsigned alpha = (tl >> 5) & 63;
                        if (alpha) {
                            auto c = tl & blendMask;
                            if (alpha != 32)
                                c = filterLanes(lanes(pixel(row[x])), c, alpha);
                            row[x] = pixel(c | (c >> 16));
                        }
                        continue;
                    }
                    auto bg = opaque ? 0u : lanes(pixel(row[x]));
                    auto tap = [&](uint32_t value) {
                        auto ink = value & blendMask;
                        return opaque ? ink : filterLanes(bg, ink, (value >> 5) & 63);
                    };
                    auto c = filterLanes(filterLanes(tap(tl), tap(tr), a.weight),
                                         filterLanes(tap(bl), tap(br), a.weight), b.weight);
                    row[x] = pixel(c | (c >> 16));
                }
            }
        };
#if WITH_SPACE && defined(CELER_APP_JOBS_V1)
        if constexpr (splitFilter) {
            static FilterLine workerLines[2];
            if ((right - left) * (bottom - top) >= 4096 &&
                screen->bytes >= sizeof(CelerAppFrameJobs)) {
                auto *jobs = reinterpret_cast<CelerAppFrameJobs *>(screen);
                int mid = (top + bottom) / 2;
                auto worker = [&]() { drawRows(mid, bottom, workerLines); };
                auto run = [](void *arg) { (*static_cast<decltype(worker) *>(arg))(); };
                if (jobs->forkFrame && jobs->joinFrame && jobs->forkFrame(jobs->ctx, run, &worker)) {
                    drawRows(top, mid, filterLines);
                    jobs->joinFrame(jobs->ctx);
                    return;
                }
            }
        }
#endif
        drawRows(top, bottom, filterLines);
        return;
    }
#endif
#if WITH_NINE_PATCH
    bool patch = defs[item.def].kind == K_NinePatchRect;
    Rect hole{};
    if (patch)
        hole = mapPatch(id, r, {left, top, right, bottom}, im, ax, ay, sw, sh);
    else
#endif
        for (int x = left; x < right; ++x)
            textureColumns[x] = ax + u.texel(x);
    for (int y = top; y < bottom; ++y) {
        auto *row = screen->pixels + y * screen->stride;
#if WITH_NINE_PATCH
        int ty = patch ? patchRows[y] : ay + v.texel(y);
        int skip = y >= hole.y && y < hole.b ? hole.x : -1;
#else
        int ty = ay + v.texel(y);
#endif
        int line = ty * AW;
        for (int x = left; x < right; ++x) {
#if WITH_NINE_PATCH
            if (x == skip) {
                x = hole.r - 1;
                continue;
            }
#endif
            int k = line + textureColumns[x];
#if WITH_SPACE
            int code = (atlas[k >> 1] >> ((k & 1) * 4)) & 15;
            if (!code)
                continue;
#if WITH_MODULATION
            auto ink = inks[code];
#else
            auto ink = colors[code];
#endif
#else
            auto ink = pixel(atlas[k]);
            if (ink == KEY)
                continue;
#if WITH_MODULATION
            if (ink == 0xffff)
                ink = white;
            else if ((item.tint & 0xffffff) != 0xffffff)
                ink = tintPaint(ink);
#endif
#endif
            unsigned alpha = atlasOpacity(item.image, textureColumns[x], ty);
#if WITH_MODULATION
            alpha = weights[alpha];
#endif
            if (alpha == 32)
                row[x] = pixel(ink);
            else if (alpha)
                row[x] = mixPixel(row[x], 32 - alpha, lanes(ink) * alpha);
        }
    }
}
