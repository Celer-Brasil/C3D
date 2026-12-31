// Font and touch masks are packed independently of the scene's RGB565 atlas.
// Paint is encoded as a 0..32 opacity followed by a 16-bit color.
// Split RGB565 into three lanes with room for a 5-bit blend weight.
constexpr uint32_t blendMask = 0x07e0f81fu;
inline uint32_t lanes(uint16_t c) {
    return (uint32_t(c) * 65537u) & blendMask;
}
inline uint16_t mixPixel(uint16_t dst, uint32_t background, uint32_t ink) {
    // Round to nearest. Truncating darkens every layer of the translucent
    // default theme: a 60% #1a1a1a button came out (24,32,24) instead of 32 gray.
    uint32_t c = ((lanes(pixel(dst)) * background + ink + 0x2008010u) >> 5) & blendMask;
    return pixel(c | (c >> 16));
}
void blend(uint16_t &dst, int paint, unsigned alpha) {
    if (!alpha)
        return;
    if (alpha >= 32) {
        dst = pixel(paint);
        return;
    }
    dst = mixPixel(dst, 32 - alpha, lanes(paint) * alpha);
}
// Let the P4 schedule independent multiplies across adjacent pixels.
// Keep the rest of the app on its normal code-size setting.
#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((optimize("O3")))
#endif
void span(int x, int end, int y, int paint) {
    if (y < dirty.y || y >= dirty.b || !(paint >> 16))
        return;
    uint16_t *row = screen->pixels + y * screen->stride;
    end = lo(end, dirty.r);
    x = hi(dirty.x, x);
    const unsigned alpha = paint >> 16;
    if (alpha >= 32) {
        const uint16_t color = pixel(paint);
        if (x < end && (reinterpret_cast<uintptr_t>(row + x) & 3))
            row[x++] = color;
        const uint32_t pair = uint32_t(color) | (uint32_t(color) << 16);
        auto *dst = reinterpret_cast<uint32_t __attribute__((may_alias)) *>(row + x);
        for (; x + 1 < end; x += 2)
            *dst++ = pair;
        if (x < end)
            row[x] = color;
        return;
    }
    const uint32_t ink = lanes(paint) * alpha;
#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
#pragma GCC unroll 4
#endif
    for (; x < end; ++x)
        row[x] = mixPixel(row[x], 32 - alpha, ink);
}
void maskBlit(int x, int y, int w, int h, int offset, int paint) {
    paint = tintPaint(paint);
    int right = lo(x + w, dirty.r), bottom = lo(y + h, dirty.b);
    for (int j = hi(y, dirty.y); j < bottom; j++) {
        auto *row = screen->pixels + j * screen->stride;
        int start = hi(x, dirty.x);
        int pos = 2 * offset + (j - y) * w + start - x;
        for (int i = start; i < right; ++i, ++pos) {
            int opacity = (coverage[pos >> 1] >> ((pos & 1) * 4)) & 15;
            if (opacity)
                blend(row[i], paint, (opacity * (paint >> 16) + 7) / 15);
        }
    }
}
float uiRoot(float square) {
#ifdef __riscv
    float dist;
    asm("fsqrt.s %0,%1" : "=f"(dist) : "f"(square));
    return dist;
#else
    return __builtin_sqrtf(square);
#endif
}
int roundInset(int radius, int y) {
    if (y >= radius)
        return 0;
    int v = 2 * (radius - y) - 1;
    float dist = uiRoot(float(4 * radius * radius - v * v));
    return radius - (int(dist) + 1) / 2;
}
// Equal adjacent border widths give concentric arcs. Sample the signed
// distance at pixel centers, in half-pixels. Only the two transition bands
// need a square root. Blend each material against the original background.
void cornerRow(int edge, int step, int y, int d, int radius, int width, const Style &s) {
    int outer = 2 * radius, inner = hi(0, outer - 2 * width);
    int dy = outer - 2 * d - 1;
    auto *row = screen->pixels + y * screen->stride;
    for (int i = 0; i < radius; ++i) {
        int x = edge + i * step;
        if (x < dirty.x || x >= dirty.r)
            continue;
        int dx = outer - 2 * i - 1, square = dx * dx + dy * dy;
        if (square >= (outer + 1) * (outer + 1))
            continue;
        int ink = s.bg;
        if (square > (inner - 1) * (inner - 1)) {
            if (width && square >= (inner + 1) * (inner + 1))
                ink = s.border;
            if (square > (outer - 1) * (outer - 1)) {
                int coverage = int(16.f * (outer + 1 - uiRoot(float(square))) + .5f);
                blend(row[x], ink, (coverage * (ink >> 16) + 16) >> 5);
                continue;
            }
            if (width && ink == s.bg && s.bg != s.border) {
                int coverage = int(16.f * (inner + 1 - uiRoot(float(square))) + .5f);
                uint16_t center = row[x];
                blend(center, s.bg, s.bg >> 16);
                blend(row[x], s.border, s.border >> 16);
                blend(row[x], pixel(center), coverage);
                continue;
            }
        }
        blend(row[x], ink, ink >> 16);
    }
}
#ifdef WITH_STYLE_SHADOWS
// Linear alpha ramp outside the offset rounded rectangle. The two straight
// spans use a constant opacity. Only corner pixels need a distance test.
void boxShadow(Rect r, const Style &s, const StyleShadow &shade) {
    const int size = shade.size, ink = tintPaint(shade.color), alpha = ink >> 16;
    const int l = r.x + shade.x, t = r.y + shade.y, right = r.r + shade.x, b = r.b + shade.y;
    const int limit = lo(right - l, b - t) / 2;
    for (int y = hi(t - size, dirty.y); y < lo(b + size, dirty.b); ++y) {
        int d = lo(y - t, b - y - 1);
        int opacity = d < 0 ? (alpha * (2 * (size + d) + 1) + size) / (2 * size) : alpha;
        auto edge = [&](int start, int step, int index) {
            int radius = lo(limit, s.radii[index]);
            int arc = d < radius ? radius : 0;
            for (int i = -size; i < arc; ++i) {
                int x = start + step * i;
                if (x < dirty.x || x >= dirty.r)
                    continue;
                float dist = -i - .5f;
                if (d < radius) {
                    float dx = radius - i - .5f, dy = radius - d - .5f;
                    dist = uiRoot(dx * dx + dy * dy) - radius;
                }
                if (dist >= size || (dist <= 0 && !shade.center))
                    continue;
                int coverage = dist <= 0 ? alpha : int(alpha * (size - dist) / size + .5f);
                blend(screen->pixels[y * screen->stride + x], ink, coverage);
            }
            return arc;
        };
        bool top = y - t < b - y - 1;
        int a = edge(l, 1, top ? 0 : 3), z = edge(right - 1, -1, top ? 1 : 2);
        if (d < 0 || shade.center)
            span(l + a, right - z, y, (ink & 65535) | (opacity << 16));
    }
}
#endif
void flatBox(Rect r, const Style &source) {
#if WITH_MODULATION
    Style s = source;
    s.bg = tintPaint(s.bg);
    s.border = tintPaint(s.border);
#else
    const Style &s = source;
#endif
    int w = r.r - r.x, h = r.b - r.y, limit = lo(w, h) / 2;
    for (int y = hi(r.y, dirty.y); y < lo(r.b, dirty.b); ++y) {
        int top = y - r.y, bottom = r.b - y - 1;
        int a = top < bottom ? 0 : 3, b = top < bottom ? 1 : 2;
        int l = lo(limit, s.radii[a]), rr = lo(limit, s.radii[b]), d = lo(top, bottom);
        int x = r.x + roundInset(l, d), end = r.r - roundInset(rr, d);
        int side = s.widths[top < bottom ? 1 : 3];
        if (s.aa && d < l && s.widths[0] == side) {
            cornerRow(r.x, 1, y, d, l, side, s);
            x = r.x + l;
        }
        if (s.aa && d < rr && s.widths[2] == side) {
            cornerRow(r.r - 1, -1, y, d, rr, side, s);
            end = r.r - rr;
        }
        if (top < s.widths[1] || bottom < s.widths[3]) {
            span(x, end, y, s.border);
            continue;
        }
        int dy = lo(top - s.widths[1], bottom - s.widths[3]);
        int left = clamp(r.x + s.widths[0] + roundInset(l - s.widths[0], dy), x, end);
        int right = clamp(r.r - s.widths[2] - roundInset(rr - s.widths[2], dy), left, end);
        span(x, left, y, s.border);
        span(left, right, y, s.bg);
        span(right, end, y, s.border);
    }
}
const Glyph &nextGlyph(const char *&s, const Face &face, bool upper) {
    unsigned cp = uint8_t(*s++);
    if (cp >= 192) {
        int n = cp >= 240 ? 3 : cp >= 224 ? 2 : 1;
        cp &= (1u << (6 - n)) - 1;
        while (n-- && (uint8_t(*s) & 192) == 128)
            cp = cp * 64 + (uint8_t(*s++) & 63);
    }
    if (cp == '\t' || cp == '\r')
        cp = ' ';
    auto *start = glyphs + face.first;
    int i = cp >= 32 && cp < 127 ? int(cp) - 32 : 95;
    while (i < face.count && unsigned(start[i].code) != cp)
        ++i;
    if (i == face.count)
        i = '?' - 32;
    return start[upper ? start[i].upper : i];
}
// Glyph advances include the distance to the next glyph. The final
// character on a line never pays that distance, including after wrapping.
inline int trailingGap(const Face &f, const char *end) {
#if WITH_FONT_SPACING
    char last = end[-1];
    return last == ' ' || last == '\t' || last == '\r' ? f.spaceGap : f.glyphGap;
#else
    (void)f;
    (void)end;
    return 0;
#endif
}
int textWidth(const char *s, const Face &face, bool upper) {
    const char *start = s;
    int width = 0;
    while (*s && *s != '\n')
        width += nextGlyph(s, face, upper).advance;
    return (width + 8 - (s == start ? 0 : trailingGap(face, s))) / 16;
}
int lines(const char *s) {
    int count = 1;
    while (*s)
        if (*s++ == '\n' && *s)
            ++count;
    return count;
}
// Manual breaks also use the Label's line spacing. Keep the pen position
// in logical units until the last step, even with fractional UI scales.
int lineOffset(int id, int rows, const Face &f) {
#ifdef WITH_LINE_METRICS
    const auto &m = lineMetrics[nodes[id].def];
    if (m.height)
        return width(rows * hi(1, m.height + m.gap));
#endif
    return rows * f.height;
}
#if WITH_FLOW
#include "flow.h"
#endif
void typography(int id, Rect r, const char *s, const Def &d, const Widget &u, int ink, int stroke
#if WITH_LABEL_ROTATION
                , const LabelPose *pose = nullptr
#endif
) {
#if WITH_LABEL_ROTATION
    bool rotated = pose && (pose->c || pose->s);
    auto glyph = [&](int x, int y, int w, int h, int offset, int paint) {
        if (rotated) pose->draw(x,y,w,h,offset,paint);
        else maskBlit(x,y,w,h,offset,paint);
    };
#else
    constexpr bool rotated = false;
    auto &glyph = maskBlit;
#endif
    auto &f = faces[u.face];
#ifdef WITH_OUTLINE_MASKS
    const StrokeMask *masks = nullptr;
    if (stroke && u.outline)
        for (const auto &set : strokeSets)
            if (set.face == u.face && set.radius == u.outline)
                masks = strokes + set.first;
#endif
    int height = 0, baseline = 0;
    int row = 0;
#if WITH_FLOW
    int mode = nodes[id].v[P_autowrap_mode].num();
    auto &m = lineMetrics[nodes[id].def];
    if (mode) {
        height = width(flowHeight(id, labelLines(id)));
        baseline = (width(m.height) - f.height) / 2;
    }
#endif
    if (!height)
        height = f.height + lineOffset(id, lines(s) - 1, f);
    const int startY = r.y + (r.b - r.y - height) * d.valign / 2 + baseline;
    int y = startY;
    while (*s && (rotated || y - u.outline + lo(0, u.dy) < dirty.b)) {
        const char *end;
        int lineWidth;
#if WITH_FLOW
        const char *next = nullptr;
        if (mode) {
            auto line = row < Paragraph::capacity ? paragraph.rows[row]
                                                  : breakLine(s, f, d.upper, mode, m.trim, r.r - r.x);
            s = line.start;
            end = line.end;
            next = line.next;
            lineWidth = line.pixels;
        } else
#endif
        {
            end = s;
            while (*end && *end != '\n')
                ++end;
            lineWidth = textWidth(s, f, d.upper);
        }
        int x = r.x + (r.r - r.x - lineWidth) * lo(2, d.align) / 2;
        int cursor = 0;
        if (!rotated && y + f.height + u.outline + hi(0, u.dy) < dirty.y)
            s = end;
#ifdef WITH_TEXT_SHADOWS
        // Draw the line's shadows first. A leftward shadow must never
        // darken the preceding letter, even on an incremental repaint.
        if (u.shadow >> 16) {
            const char *p = s;
            int offset = 0;
            while (p < end) {
                auto &g = nextGlyph(p, f, d.upper);
                glyph(x + g.x + ((offset + 8) >> 4) + u.dx, y + g.y + u.dy, g.w, g.h, g.offset, u.shadow);
                offset += g.advance;
            }
        }
#endif
        // Finish all outlines before filling the letters. Wide strokes on
        // a following glyph must not erase the preceding glyph's fill.
        for (int pass = stroke && u.outline ? 0 : 1; pass < 2; ++pass) {
            auto p = s;
            cursor = 0;
            while (p < end) {
                auto &g = nextGlyph(p, f, d.upper);
                int l = x + g.x + ((cursor + 8) >> 4), t = y + g.y;
                if (!pass) {
#ifdef WITH_OUTLINE_MASKS
                    if (masks) {
                        const auto &m = masks[&g - (glyphs + f.first)];
                        glyph(l - g.x + m.x, t - g.y + m.y, m.w, m.h, m.offset, stroke);
                    }
#else
                    for (int j = -u.outline; j <= u.outline; j++)
                        for (int i = -u.outline; i <= u.outline; i++)
                            if (i * i + j * j <= u.outline * u.outline && (i || j))
                                glyph(l + i, t + j, g.w, g.h, g.offset, stroke);
#endif
                } else glyph(l, t, g.w, g.h, g.offset, ink);
                cursor += g.advance;
            }
        }
        s = end;
#if WITH_FLOW
        if (mode) {
            if (!next)
                break;
            s = next;
        } else
#endif
        if (*s)
            ++s;
        if (*s)
            y = startY + lineOffset(id, ++row, f);
    }
}
void drawPad(const Pad &p) {
#ifdef WITH_PAD_ARCS
    bool down = touchZone(p);
    int y = p.y + (down ? 2 : 0);
    if (p.x + 42 <= dirty.x || p.x - 42 >= dirty.r || y + 45 <= dirty.y || y - 42 >= dirty.b)
        return;
    const int rim = down ? 0x20ffff : (p.accent & 65535) | 0x170000;
    const int center = down ? p.accent : 0x1708e5;
    for (int j = hi(-42, dirty.y - y - 3); j < lo(42, dirty.b - y); ++j) {
        const auto &arc = padArcs[j < 0 ? -j - 1 : j];
        int line = y + j;
        // Paint the offset shadow before the disc, even for a partial row.
        span(p.x - arc.end, p.x + arc.end, line + 3, 0x080000);
        if (line < dirty.y)
            continue;
        span(p.x - arc.start, p.x + arc.start, line, center);
        auto *row = screen->pixels + line * screen->stride;
        for (int i = arc.start; i < arc.end; ++i) {
            int weight = padWeights[arc.offset + i - arc.start];
            int alpha = rim >> 16, color = rim;
            if (weight <= 32)
                alpha = (weight * alpha + 16) >> 5;
            else {
                // Both materials have equal opacity in each button state.
                uint16_t shade = pixel(rim);
                blend(shade, center, weight - 32);
                color = pixel(shade);
            }
            int a = p.x - 1 - i, b = p.x + i;
            if (a >= dirty.x && a < dirty.r)
                blend(row[a], color, alpha);
            if (b >= dirty.x && b < dirty.r)
                blend(row[b], color, alpha);
        }
    }
    maskBlit(p.x - 24, y - 24, 48, 48, p.offset, down ? 0x2008e5 : p.accent);
#endif
}
