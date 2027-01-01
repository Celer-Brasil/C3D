// All input, simulation and rendering stay in the CLRN image. The OS only
// supplies a clock, touches and the retained RGB565 frame for this tick.
constexpr int SX = 1024, SY = 600;
int ox, oy;
#if WITH_SPACE
alignas(2) uint8_t atlas[uiDataBytes];
inline int atlasIndex(int k) {
    unsigned pos = unsigned(k) >> 1;
#ifdef APP_ATLAS_PAGES
    uint16_t page;
    __builtin_memcpy(&page, atlas + 2*(pos >> 6), sizeof(page));
    pos = APP_ATLAS_PAGES + 64*page + (pos & 63);
#endif
    return (atlas[pos] >> ((k & 1)*4)) & 15;
}
#else
uint16_t atlas[AW * AH];
#endif
int width(float x) {
    return roundToInt(x * Z);
}
uint16_t pixel(int c) {
    return __builtin_bswap16(uint16_t(c));
}
struct Rect {
    int x, y, r, b;
};
Rect dirty;
void damage(Rect a) {
    dirty.x = lo(a.x, dirty.x);
    dirty.y = lo(a.y, dirty.y);
    dirty.r = hi(a.r, dirty.r);
    dirty.b = hi(a.b, dirty.b);
}
void blend(uint16_t &dst, int paint, unsigned alpha);
#if WITH_MODULATION
uint32_t cascadeColor(uint32_t parent, uint32_t child) {
    if (parent == 0xffffffffu)
        return child;
    uint32_t c = 0;
    for (int i = 0; i < 32; i += 8)
        c |= ((((parent >> i) & 255) * ((child >> i) & 255) + 127) / 255) << i;
    return c;
}
// Only active during the paint of this item, including nested style/glyph calls.
uint32_t canvasTint = 0xffffffffu;
struct TintScope {
    uint32_t saved;
    TintScope(uint32_t tint) : saved(canvasTint) { canvasTint = tint; }
    ~TintScope() { canvasTint = saved; }
};
int tintPaint(int paint) {
    if (canvasTint == 0xffffffffu)
        return paint;
    int opacity = ((paint >> 16) * (canvasTint >> 24) + 127) / 255;
    if ((canvasTint & 0xffffff) == 0xffffff)
        return (paint & 65535) | opacity << 16;
    int r = (((paint >> 11) & 31) * (canvasTint & 255) + 127) / 255;
    int g = (((paint >> 5) & 63) * ((canvasTint >> 8) & 255) + 127) / 255;
    int b = ((paint & 31) * ((canvasTint >> 16) & 255) + 127) / 255;
    return opacity << 16 | r << 11 | g << 5 | b;
}
#else
constexpr int tintPaint(int paint) { return paint; }
#endif
inline unsigned atlasOpacity(int index, int x, int y) {
#ifdef WITH_ATLAS_ALPHA
    const auto &m = textureMasks[index];
    if (unsigned(x - m.x) < unsigned(m.w) && unsigned(y - m.y) < unsigned(m.h))
        return coverage[m.offset + (x - m.x) * m.dx + (y - m.y) * m.dy];
#endif
    return 32;
}
inline void compositeAtlas(uint16_t &dst, int index, int x, int y, uint16_t texel) {
    if (texel == pixel(KEY))
        return;
    unsigned alpha = atlasOpacity(index, x, y);
#if WITH_MODULATION
    if (canvasTint != 0xffffffffu) {
        int ink = tintPaint(pixel(texel) | (alpha << 16));
        blend(dst, ink, ink >> 16);
        return;
    }
#endif
    if (alpha == 32)
        dst = texel;
    else
        blend(dst, pixel(texel), alpha);
}
void fill(int x, int y, int w, int h, int color) {
    if (color < 0)
        return;
    int ink = tintPaint(color | 32 << 16);
    int r = lo(x + w, dirty.r), end = lo(y + h, dirty.b);
    x = hi(x, dirty.x);
    y = hi(y, dirty.y);
    if ((ink >> 16) >= 32) {
        const uint16_t c = pixel(ink);
        const uint32_t pair = uint32_t(c) | (uint32_t(c) << 16);
        for (; y < end; y++) {
            auto *dst = screen->pixels + y * screen->stride;
            int i = x;
            if (i < r && (reinterpret_cast<uintptr_t>(dst + i) & 3))
                dst[i++] = c;
            auto *p = reinterpret_cast<uint32_t __attribute__((may_alias)) *>(dst + i);
            for (; i + 1 < r; i += 2)
                *p++ = pair;
            if (i < r)
                dst[i] = c;
        }
        return;
    }
    for (; y < end; y++) {
        auto *dst = screen->pixels + y * screen->stride;
        for (int i = x; i < r; i++)
            blend(dst[i], ink, ink >> 16);
    }
}
void blit(int x, int y, int index, int u, int v, int w, int h) {
    if (index < 0 || index >= int(sizeof(images) / sizeof(*images)) - 1) {
        fail(51);
        return;
    }
    auto im = images[index];
#if WITH_SPACE
#ifdef WITH_ATLAS_ALPHA
    const auto *colors = palette + index * 16;
#else
    const auto *colors = palette;
#endif
    if (Z != AZ) {
        int right = lo(x + width(w), dirty.r), bottom = lo(y + width(h), dirty.b);
        int sx = roundToInt((im.x + u) * AZ), sy = roundToInt((im.y + v) * AZ);
        constexpr int ratio = int(AZ / Z * 65536.f + 0.5f);
        for (int j = hi(y, dirty.y); j < bottom; ++j) {
            int v0 = sy + (((j - y) * ratio) >> 16);
            if (unsigned(v0) >= AH)
                continue;
            auto *dst = screen->pixels + j * screen->stride;
            for (int i = hi(x, dirty.x); i < right; ++i) {
                int u0 = sx + (((i - x) * ratio) >> 16);
                if (unsigned(u0) >= AW)
                    continue;
                int k = v0 * AW + u0;
                int c = colors[atlasIndex(k)];
                compositeAtlas(dst[i], index, u0, v0, pixel(c));
            }
        }
        return;
    }
#endif
    int sx = width(im.x + u), sy = width(im.y + v);
    int left = hi(x, dirty.x), right = lo(lo(x + width(w), dirty.r), x + AW - sx);
    int top = hi(y, dirty.y), end = lo(lo(y + width(h), dirty.b), y + AH - sy);
    if (left >= right || top >= end || sx < 0 || sy < 0)
        return;
    for (int j = top; j < end; j++) {
        int pos = (sy + j - y) * AW + sx + (left - x);
        auto *dst = screen->pixels + j * screen->stride;
        for (int i = left; i < right; i++) {
#if WITH_SPACE
            auto c = pixel(colors[atlasIndex(pos)]);
            ++pos;
#else
            auto c = atlas[pos++];
#endif
            compositeAtlas(dst[i], index, sx + i - x, sy + j - y, c);
        }
    }
}
void label(const char *s, int x, int y, int index, int cols, int rows, int first, bool upper = false) {
    if (index < 0 || cols <= 0 || rows <= 0)
        return;
    int w = images[index].w / cols, h = images[index].h / rows;
    int dx = 0;
    for (; *s; s++) {
        int code = uint8_t(*s);
        if (code >= 192 && s[1]) {
            code = (code & 31) * 64 + (uint8_t(*++s) & 63);
        }
        if (upper && code >= 'a' && code <= 'z')
            code -= 32;
        code -= first;
        if (code >= 0 && code < cols * rows)
            blit(x + width(dx), y, index, code % cols * w, code / cols * h, w, h);
        dx += w;
    }
}
#if WITH_LABEL_ROTATION
#include "label_rotation.h"
#endif
#include "ui.h"
#if WITH_PARTICLES
#include "particles.h"
#endif
#if WITH_BILLBOARDS || WITH_LABEL3
#include "overlay.h"
#endif
#if WITH_LABEL3
#include "label3.h"
#endif
#if WITH_LAYOUT
#include "layout.h"
#endif
struct Item {
    Rect box;
    int def, image, caption, state;
    float value;
    bool active;
    uint8_t wrap;
#if WITH_DYNAMIC_INK
    int ink, stroke;
#endif
#if WITH_LABEL_ROTATION
    LabelPose pose;
#endif
#if WITH_MODULATION
    uint32_t tint;
#endif
#if WITH_TEXTURE_RECTS || WITH_NINE_PATCH || WITH_BUTTON_ICONS || WITH_SLIDER_SKINS
    uint8_t texture;
#endif
#if WITH_PROGRESS_BAR
    uint8_t progress;
#endif
};
Item last[MAX_NODES + 1];
#if WITH_TEXTURE_RECTS || WITH_NINE_PATCH || WITH_BUTTON_ICONS || WITH_TEXTURE_PROGRESS || WITH_SLIDER_SKINS
uint16_t textureColumns[SX];
#endif
#if WITH_TEXTURE_RECTS || WITH_NINE_PATCH || WITH_BUTTON_ICONS || WITH_SLIDER_SKINS
#include "texture_rect.h"
#endif
#if WITH_BUTTON_ICONS
#include "button_icon.h"
#endif
#if WITH_SCROLL
#include "scrollbars.h"
#endif
// Start of a centered separator stroke. Odd widths snap like a hairline.
inline int separatorOffset(int size, int thickness) {
    return thickness & 1 ? (size + 1) / 2 - thickness / 2 : (size - thickness) / 2;
}
// Godot expands the style only. Layout, text and input keep the Control rect.
inline Rect styleRect(Rect r, int style) {
#ifdef WITH_STYLE_EXPANSION
    const auto &e = styleExpansion[style];
    r.x -= e[0];
    r.y -= e[1];
    r.r += e[2];
    r.b += e[3];
#endif
    return r;
}
// Keep visual overflow separate from layout, scroll clipping and hit tests.
Rect paintedBounds(const Item &item) {
#if WITH_TEXTURE_RECTS
    if (item.image >= 0 && defs[item.def].kind == K_TextureRect)
        return textureBounds(item);
#endif
    Rect r = item.box;
#if WITH_TEXTURE_PROGRESS
    if (defs[item.def].kind == K_TextureProgressBar) {
        int bar = widgets[widgetIndex[item.def]].progress;
        bool stretch = progressMargins[bar][0] >= 0;
        for (auto &layer : progressBars[bar]) {
            if (!layer.w)
                continue;
            r.r = hi(r.r, (stretch ? item.box.r : item.box.x + layer.w) + layer.x);
            r.b = hi(r.b, (stretch ? item.box.b : item.box.y + layer.h) + layer.y);
            r.x = lo(r.x, item.box.x + layer.x);
            r.y = lo(r.y, item.box.y + layer.y);
        }
    }
#endif
#if defined(WITH_STYLE_SHADOWS) || defined(WITH_STYLE_EXPANSION) || defined(WITH_TEXT_SHADOWS)
    const auto &u = widgets[widgetIndex[item.def]];
#endif
#ifdef WITH_TEXT_SHADOWS
    if (item.caption && u.face && (u.shadow >> 16)) {
        r.x += lo(0, u.dx);
        r.y += lo(0, u.dy);
        r.r += hi(0, u.dx);
        r.b += hi(0, u.dy);
    }
#endif
#if defined(WITH_STYLE_SHADOWS) || defined(WITH_STYLE_EXPANSION)
    auto includeStyle = [&](int style) {
        Rect ink = styleRect(item.box, style);
#ifdef WITH_STYLE_SHADOWS
        const auto &s = shades[style];
        if (s.size) {
            ink.x += lo(0, s.x - s.size);
            ink.y += lo(0, s.y - s.size);
            ink.r += hi(0, s.x + s.size);
            ink.b += hi(0, s.y + s.size);
        }
#endif
        r.x = lo(r.x, ink.x);
        r.y = lo(r.y, ink.y);
        r.r = hi(r.r, ink.r);
        r.b = hi(r.b, ink.b);
    };
    includeStyle(u.style[item.state]);
#if WITH_PROGRESS_BAR
    if (defs[item.def].kind == K_ProgressBar)
        includeStyle(u.style[1]);
#endif
#endif
#if WITH_LABEL_ROTATION
    if (item.caption && defs[item.def].kind == K_Label) {
        int border = widgets[widgetIndex[item.def]].outline;
        r = item.pose.bounds({r.x-border, r.y-border, r.r+border, r.b+border});
    }
#endif
    return r;
}
int order[MAX_NODES + 1], count;
void layout(int id, float px, float py, bool visible, uint32_t inherited = 0xffffffffu) {
    if (!id)
        return;
    Node &n = nodes[id];
    auto &d = def(id);
    auto &v = n.v;
#if WITH_CANVAS_LAYERS
    if (d.kind == K_CanvasLayer) {
        for (int child = n.first; child; child = nodes[child].next)
            layout(child, 0, 0, visible && truth(v[P_visible]) && !n.queued);
        return;
    }
#endif
#if WITH_SPACE
    if (d.kind >= K_Node3D) {
        for (int child = n.first; child; child = nodes[child].next)
            layout(child, px, py, visible && truth(v[P_visible]));
        return;
    }
#endif
#if WITH_MODULATION
    inherited = cascadeColor(inherited, v[P_modulate].i);
#endif
    float wx = px + v[P_position].x;
    float wy = py + v[P_position].y;
    visible = visible && truth(v[P_visible]) && !n.queued;
    int mode = drawMode(id);
    int state = mode == 3 ? 2 : (mode == 1 || mode == 4);
    const auto &u = widgets[widgetIndex[n.def]];
    int img = d.image;
#if WITH_TOUCH_BUTTONS
    if (d.kind == K_TouchScreenButton && n.touchHeld && u.pressed >= 0)
        img = u.pressed;
#endif
#if WITH_NINE_PATCH
    if (d.kind == K_NinePatchRect)
        img = v[P_texture].t ? v[P_texture].i : -1;
#endif
    if (d.kind == K_TextureButton)
        img = v[P_texture_normal].t ? v[P_texture_normal].i : -1;
    if (d.kind == K_TextureButton && state && (state == 2 ? u.disabled : u.pressed) >= 0)
        img = state == 2 ? u.disabled : u.pressed;
#if WITH_CHECKBOX
    if (d.kind == K_CheckBox) {
        if (state == 2)
            img = truth(v[P_button_pressed]) ? checkedDisabled[n.def] : u.disabled;
        else if (state)
            img = u.pressed;
    }
#endif
    if (d.kind == K_Button)
        img = icon(str(v[P_theme_type_variation]), img);
    if (img >= int(sizeof(images) / sizeof(*images)) - 1) {
        fail(51);
        return;
    }
    int x = ox + width(wx), y = oy + width(wy);
    int w = width(v[P_size].x), h = width(v[P_size].y);
#if WITH_SEPARATORS
    if (d.kind == K_HSeparator) {
        x -= width(d.hx);
        w += width(d.hx) + width(d.hy);
    } else if (d.kind == K_VSeparator) {
        y -= width(d.hx);
        h += width(d.hx) + width(d.hy);
    }
#endif
    if (img >= 0
#if WITH_BUTTON_ICONS
        && !buttonIconIndex[n.def]
#endif
#if WITH_TEXTURE_RECTS
        && d.kind != K_TextureRect
#endif
#if WITH_NINE_PATCH
        && d.kind != K_NinePatchRect
#endif
    ) {
        int iw = width(images[img].w), ih = width(images[img].h);
#if WITH_TOUCH_BUTTONS
        if (d.kind == K_TouchScreenButton) {
            const auto &area = touchAreas[touchIndex[n.def]];
            iw = width(images[img].w * area.sx);
            ih = width(images[img].h * area.sy);
        }
#endif
        if (d.centered) {
            x -= iw / 2;
            y -= ih / 2;
        }
        w = hi(w, iw);
        h = hi(h, ih);
    }
    int caption = v[P_text].i;
    if (caption && d.font >= 0) {
        int len = 0;
        for (auto p = str(v[P_text]); *p; p++)
            if ((uint8_t(*p) & 192) != 128)
                len++;
        int cw = width(len * (images[d.font].w / d.cols)), ch = width(images[d.font].h / d.rows);
        if (d.expand && cw > w)
            x -= cw - w;
        w = hi(w, cw);
        h = hi(h, ch);
    }
    if (visible && caption && u.face && d.kind == K_Label) {
        auto &face = faces[u.face];
        const char *s = str(v[P_text]);
#if WITH_FLOW
        if (v[P_autowrap_mode].num()) {
            // The layout pass already measured the whole paragraph. Avoid
            // walking long strings on every unchanged frame.
            h = hi(h, width(required[id][1]));
        } else
#endif
        {
            int cw = 0;
            for (auto *p = s; *p;) {
                cw = hi(cw, textWidth(p, face, d.upper));
                while (*p && *p != '\n')
                    ++p;
                if (*p)
                    ++p;
            }
            if (d.expand && cw > w)
                x -= cw - w;
            w = hi(cw, w);
            h = hi(face.height + lineOffset(id, lines(s) - 1, face), h);
        }
    }
    auto &old = last[id];
    Item item = {{x, y, x + w, y + h},     n.def, img, caption, state, v[P_value].real(),
                 visible && w > 0 && h > 0};
#if WITH_MODULATION
    item.tint = cascadeColor(inherited, v[P_self_modulate].i);
#endif
#if WITH_DYNAMIC_INK
    auto paintColor = [](const V &value, int fallback) {
        if (value.t != COLOR) return fallback;
        uint32_t c = value.i;
        return int((((c >> 24) * 32 + 127) / 255 << 16) |
                   ((c & 248) << 8) | ((c >> 5) & 2016) | ((c >> 19) & 31));
    };
    const auto &colors = n.v;
    item.ink = state ? u.ink[state] : paintColor(colors[P_font_ink], u.ink[state]);
    item.stroke = paintColor(colors[P_outline_ink], u.stroke);
#endif
#if WITH_LABEL_ROTATION
    if (caption && d.kind == K_Label && v[P_rotation].real())
        item.pose.set(item.box, v[P_pivot_offset], v[P_pivot_offset_ratio], v[P_rotation].real());
#endif
#if WITH_FLOW
    item.wrap = v[P_autowrap_mode].num();
#endif
#if WITH_TEXTURE_RECTS
    if (d.kind == K_TextureRect)
        item.texture = (v[P_stretch_mode].num() & 7) | (truth(v[P_flip_h]) ? 8 : 0) |
                       (truth(v[P_flip_v]) ? 16 : 0);
#endif
#if WITH_PROGRESS_BAR
    if (isBar(d.kind)) {
        item.value = read(node(id), P_ratio).real();
        item.progress = (v[P_fill_mode].num() & 3) | (truth(v[P_show_percentage]) ? 4 : 0);
    }
#endif
#if WITH_SCROLL
    if (d.kind == K_ScrollContainer)
        positionScroll(id);
    if (d.kind == K_ScrollContainer && views[id].repaint) {
        if (item.active)
            damage(item.box);
        views[id].repaint = false;
    }
#endif
    if (
#if WITH_NINE_PATCH
        n.patchDirty ||
#endif
#if WITH_MODULATION
        item.tint != old.tint ||
#endif
#if WITH_PROGRESS_BAR
        item.progress != old.progress ||
#endif
#if WITH_TEXTURE_RECTS
        item.texture != old.texture ||
#endif
#if WITH_DYNAMIC_INK
        item.ink != old.ink || item.stroke != old.stroke ||
#endif
#if WITH_LABEL_ROTATION
        item.pose.changed(old.pose) ||
#endif
        item.wrap != old.wrap || item.active != old.active || item.def != old.def || item.image != old.image ||
        item.state != old.state || item.caption != old.caption || item.value != old.value || x != old.box.x ||
        y != old.box.y || x + w != old.box.r || y + h != old.box.b) {
        if (old.active)
            damage(paintedBounds(old));
        if (item.active)
            damage(paintedBounds(item));
        old = item;
#if WITH_NINE_PATCH
        n.patchDirty = false;
#endif
    }
    if (item.active) {
        int slot = count++;
#if WITH_PAINT_ORDER
        // Stable on equal layer and z. Hit testing uses the reverse order.
        while (slot && paintOrder[nodes[order[slot-1]].def] > paintOrder[n.def]) {
            order[slot] = order[slot-1];
            --slot;
        }
#endif
        order[slot] = id;
    }
    for (int child = n.first; child; child = nodes[child].next)
        layout(child, wx, wy, visible, inherited);
}
#if WITH_TEXTURE_PROGRESS
// Map a pixel center in the complete bar, even during a partial repaint.
// The fill clips the stretched texture. Its leading edge never moves the UV.
int barTexel(int p, int size, int source, int first, int last) {
    if (p < first)
        return lo(p, source - 1);
    if (p >= size - last)
        return hi(0, source - (size - p));
    int span = size - first - last;
    int middle = hi(0, source - first - last);
    return lo(source - 1, first + int((2.f * (p - first) + 1) * middle / (2 * span)));
}
#endif
void paint(int id) {
    const auto &d = def(id);
    const Item &it = last[id];
#if WITH_MODULATION
    // Invisible touch regions still participate in layout and hit testing.
    if (!(it.tint >> 24)) return;
#endif
    Rect r = it.box;
    Rect bounds = paintedBounds(it);
    if (bounds.r <= dirty.x || bounds.x >= dirty.r || bounds.b <= dirty.y || bounds.y >= dirty.b)
        return;
    int x = r.x, y = r.y, w = r.r - x, h = r.b - y;
    const auto &u = widgets[widgetIndex[it.def]];
#if WITH_MODULATION
    TintScope tint(it.tint);
#endif
    int state = it.state;
#if WITH_SEPARATORS
    if (d.kind == K_HSeparator || d.kind == K_VSeparator) {
        // Godot centra o traço do StyleBoxLine e arredonda para o pixel inteiro:
        // um traço de 1 px num controle de 4 px fica na terceira linha.
        int t = hi(1, width(d.thickness));
        if (d.kind == K_HSeparator)
            fill(x, y + separatorOffset(h, t), w, t, d.color);
        else
            fill(x + separatorOffset(w, t), y, t, h, d.color);
        return;
    }
#endif
    int style = u.style[state];
    if (style) {
        Rect ink = styleRect(r, style);
#ifdef WITH_STYLE_SHADOWS
        if (shades[style].size)
            boxShadow(ink, styles[style], shades[style]);
#endif
        flatBox(ink, styles[style]);
    } else if (d.kind == K_ColorRect || d.kind == K_PanelContainer)
        fill(x, y, w, h, d.color);
    if (!style && d.kind == K_PanelContainer && d.thickness > 0) {
        int t = hi(1, width(d.thickness));
        fill(x, y, w, t, d.border);
        fill(x, y + h - t, w, t, d.border);
        fill(x, y, t, h, d.border);
        fill(x + w - t, y, t, h, d.border);
    }
#if WITH_PROGRESS_BAR
    if (d.kind == K_ProgressBar) {
        int mode = it.progress & 3;
        int length = roundToInt(it.value * (mode < 2 ? w : h));
        if (length > 0) {
            Rect bar = r;
            if (mode == 0) bar.r = r.x + length;
            if (mode == 1) bar.x = r.r - length;
            if (mode == 2) bar.b = r.y + length;
            if (mode == 3) bar.y = r.b - length;
            int fill = u.style[1];
            bar = styleRect(bar, fill);
#ifdef WITH_STYLE_SHADOWS
            if (shades[fill].size)
                boxShadow(bar, styles[fill], shades[fill]);
#endif
            flatBox(bar, styles[fill]);
        }
        if ((it.progress & 4) && u.face) {
            TextBuffer<8> label{};
            label.digits(int(100 * it.value));
            label.add('%');
            typography(id, r, label.b, d, u, u.ink[0], u.stroke);
        }
        return;
    }
#endif
#if WITH_TEXTURE_PROGRESS
    if (d.kind == K_TextureProgressBar) {
        float t = it.value;
        int mode = it.progress & 3;
        auto m = progressMargins[u.progress];
        bool stretch = m[0] >= 0;
        for (int k = 0; k < 3; ++k) {
            const auto &layer = progressBars[u.progress][k];
            int left = x + layer.x, top = y + layer.y;
            if (!layer.w || !layer.h)
                continue;
            int tw = stretch ? w : layer.w, th = stretch ? h : layer.h;
            int right = left + tw, bottom = top + th;
            int x0 = left, y0 = top;
            if (k == 1) {
                int bw = clamp(roundToInt(tw * t), 0, tw);
                int bh = clamp(roundToInt(th * t), 0, th);
                if (mode == 0) right = left + bw;
                if (mode == 1) x0 = right - bw;
                if (mode == 2) bottom = top + bh;
                if (mode == 3) y0 = bottom - bh;
            }
            x0 = hi(x0, dirty.x);
            right = lo(right, dirty.r);
            y0 = hi(y0, dirty.y);
            bottom = lo(bottom, dirty.b);
            if (x0 >= right || y0 >= bottom)
                continue;
            if (stretch)
                for (int i = x0; i < right; ++i)
                    textureColumns[i] = barTexel(i - left, tw, layer.w, m[0], m[2]);
            for (int j = y0; j < bottom; ++j) {
                auto *row = screen->pixels + j * screen->stride;
                int sy = stretch ? barTexel(j - top, th, layer.h, m[1], m[3]) : j - top;
                auto *line = coverage + layer.offset + 3 * sy * layer.w;
                for (int i = x0; i < right; ++i) {
                    auto *p = line + 3 * (stretch ? textureColumns[i] : i - left);
                    if (!p[2])
                        continue;
                    int ink = tintPaint(p[0] | (p[1] << 8) | (p[2] << 16));
                    blend(row[i], ink, ink >> 16);
                }
            }
        }
    }
#endif
#if WITH_SCROLL
    if (d.kind == K_ScrollContainer)
        drawScroll(id);
#endif
    if (d.kind == K_HSlider) {
        auto &v = nodes[id].v;
        float min = v[P_min_value].real(), span = v[P_max_value].real() - min;
#if WITH_SLIDER_SKINS
        const auto &skin = sliderSkins[sliderIndex[it.def]];
        if (skin.track || skin.grabber[0] >= 0) {
            // Como o Slider do Godot: trilho com a altura mínima do estilo, área
            // até o grabber e o ícone na posição do valor. Com o dedo, destacado.
            bool lit = held(id) && hovered(id);
            int grabber = skin.grabber[state == 2 ? 2 : lit ? 1 : 0];
            int gw = grabber >= 0 ? width(images[grabber].w) : h, gh = grabber >= 0 ? width(images[grabber].h) : h;
            int reach = span > 0 ? roundToInt((it.value - min) * (w - gw) / span) : 0;
            int top = y + (h - skin.trackH) / 2, over = y + (h - skin.areaH) / 2;
            if (skin.track)
                flatBox({x, top, r.r, top + skin.trackH}, styles[skin.track]);
            if ((lit ? skin.lit : skin.area) && reach + gw / 2 > 0)
                flatBox({x, over, x + reach + gw / 2, over + skin.areaH}, styles[lit ? skin.lit : skin.area]);
            if (grabber >= 0) {
                Item icon = it;
                icon.image = grabber;
                icon.texture = SCALE;
                icon.box = {x + reach, y + (h - gh) / 2, x + reach + gw, y + (h - gh) / 2 + gh};
                textureRect(icon, id);
            }
            return;
        }
#endif
        int k = span > 0 ? roundToInt((it.value - min) * (w - h) / span) : 0;
        fill(x, y + h / 2 - 2, w, 4, 0x630c);
        fill(x + k, y, h, h, 0xdfff);
        return;
    }
    if (!style && d.bg >= 0)
        fill(x, y, w, h, d.bg);
#if WITH_TEXTURE_RECTS || WITH_NINE_PATCH
    if (it.image >= 0 && (d.kind == K_TextureRect
#if WITH_TOUCH_BUTTONS
                          || d.kind == K_TouchScreenButton
#endif
#if WITH_NINE_PATCH
                          || d.kind == K_NinePatchRect
#endif
                          )) {
        textureRect(it, id);
        return;
    }
#endif
#if WITH_BUTTON_ICONS
    if (it.image >= 0 && buttonIconIndex[it.def])
        r = buttonIcon(id, it, buttonIcons[buttonIconIndex[it.def]]);
    else
#endif
    if (it.image >= 0) {
        Image im = images[it.image];
        bool centered = d.kind == K_Button && !it.caption;
        blit(x + (centered ? (w - width(im.w)) / 2 : 0), y + (centered ? (h - width(im.h)) / 2 : 0), it.image,
             0, 0, im.w, im.h);
    }
    if (it.caption && u.face) {
#if WITH_DYNAMIC_INK
        int ink = it.ink, stroke = it.stroke;
#else
        int ink = u.ink[state], stroke = u.stroke;
#endif
        typography(id, r, str(nodes[id].v[P_text]), d, u, ink, stroke
#if WITH_LABEL_ROTATION
                   , &it.pose
#endif
        );
    }
    else if (it.caption && d.font >= 0) {
        auto s = str(nodes[id].v[P_text]);
        int len = 0;
        for (auto p = s; *p; p++)
            if ((uint8_t(*p) & 192) != 128)
                len++;
        int tw = width(len * (images[d.font].w / d.cols)), th = width(images[d.font].h / d.rows);
        label(s, x + (w - tw) * d.align / 2, y + (h - th) * d.valign / 2, d.font, d.cols, d.rows, d.first,
              d.upper);
    }
}
Rect clipped(int id, Rect area) {
#if WITH_LAYOUT
    for (int p = nodes[id].parent; p; p = nodes[p].parent) {
        if (!metricsFor(p).clip)
            continue;
        auto r = last[p].box;
        if (def(p).kind == K_ScrollContainer) {
            auto &m = metricsFor(p);
            r.x += width(m.pad[0]);
            r.y += width(m.pad[1]);
#if WITH_SCROLL
            r.r -= width(views[p].inset[1]);
            r.b -= width(views[p].inset[0]);
#endif
            r.r -= width(m.pad[2]);
            r.b -= width(m.pad[3]);
        }
        area = {hi(area.x, r.x), hi(area.y, r.y), lo(area.r, r.r), lo(area.b, r.b)};
    }
#endif
    return area;
}
uint32_t began;
bool wasDown;
void activateButton(int id) {
    auto &v = nodes[id].v;
    if (truth(v[P_toggle_mode])) {
        bool on = !truth(v[P_button_pressed]);
#if WITH_BUTTON_GROUPS
        // Godot emits toggled(true) again on reselecting a radio button.
        // Explicit script assignments still use the ordinary setter.
        if (!on && buttonGroup[nodes[id].def] > 0)
            emit(id, S_toggled, {boolean(true)});
        else
#endif
            write(node(id), P_button_pressed, boolean(on));
    }
    emit(id, S_pressed, {});
}
bool contains(Rect box, int x, int y) {
    return x >= box.x && y >= box.y && x < box.r && y < box.b;
}
#if WITH_LAYOUT
int scrollOwner, scrollGeneration, originX, originY, startX, startY;
bool scrolling;
void dragScroll(int x, int y) {
    if (x < 0) {
#if WITH_SCROLL
        if (gripAxis >= 0) {
            damage(last[gripOwner].box);
            gripAxis = -1;
        }
#endif
        scrollOwner = 0;
        return;
    }
    if (!wasDown) {
        scrolling = false;
        scrollOwner = 0;
        for (int i = count - 1; i >= 0; --i) {
            int id = order[i];
            if (!canProcess(id) || !contains(clipped(id, last[id].box), x, y))
                continue;
            if (def(id).kind == K_ScrollContainer) {
                scrollOwner = id;
                scrollGeneration = nodes[id].gen;
                originX = x;
                originY = y;
                startX = nodes[id].v[P_scroll_horizontal].num();
                startY = nodes[id].v[P_scroll_vertical].num();
#if WITH_SCROLL
                for (int axis = 0; axis < 2; ++axis) {
                    auto bar = barRects(id, axis);
                    if (!contains(bar.track, x, y))
                        continue;
                    scrolling = true;
                    if (contains(bar.grip, x, y)) {
                        gripAxis = axis;
                        gripOwner = id;
                        gripGeneration = nodes[id].gen;
                    } else {
                        int sign = (axis ? y < bar.grip.y : x < bar.grip.x) ? -1 : 1;
                        int dest = (axis ? startY : startX) + sign * views[id].room[axis];
                        write(node(id), axis ? P_scroll_vertical : P_scroll_horizontal, integer(dest));
                        scrollOwner = 0;
                    }
                    damage(last[id].box);
                    return;
                }
#endif
                break;
            }
            if (textButton(def(id).kind) || def(id).kind == K_TextureButton || def(id).kind == K_HSlider) {
                int p = nodes[id].parent;
                while (p && def(p).kind != K_ScrollContainer)
                    p = nodes[p].parent;
                if (!p || def(id).kind == K_HSlider)
                    break;
            }
        }
    }
    if (!scrollOwner || nodes[scrollOwner].gen != scrollGeneration || !canProcess(scrollOwner))
        return;
    int dx = originX - x, dy = originY - y;
#if WITH_SCROLL
    if (gripAxis >= 0) {
        auto bar = barRects(scrollOwner, gripAxis);
        if (bar.travel > 0) {
            int delta = roundToInt(float(gripAxis ? dy : dx) * bar.limit / bar.travel);
            write(node(scrollOwner), gripAxis ? P_scroll_vertical : P_scroll_horizontal,
                  integer((gripAxis ? startY : startX) - delta));
            damage(last[scrollOwner].box);
        }
        return;
    }
#endif
    if (!scrolling && dx >= -6 && dx <= 6 && dy >= -6 && dy <= 6)
        return;
    scrolling = true;
    if (pressed && held(pressed))
        endPress(pressed);
    write(node(scrollOwner), P_scroll_horizontal, integer(startX + roundToInt(dx / Z)));
    write(node(scrollOwner), P_scroll_vertical, integer(startY + roundToInt(dy / Z)));
}
#endif
void pointerInput(int x, int y) {
    if (pressed && held(pressed) && !canProcess(pressed)) endPress(pressed);
    if (hover && !canProcess(hover)) hover = 0;
#if WITH_LAYOUT
    dragScroll(x, y);
#endif
    if (x >= 0) {
        hover = 0;
        for (int i = count - 1; i >= 0; --i) {
            int id = order[i], kind = def(id).kind;
            if (!textButton(kind) && kind != K_HSlider && kind != K_TextureButton)
                continue;
            if (canProcess(id) && contains(clipped(id, last[id].box), x, y)) {
                hover = id;
                hoverGen = nodes[id].gen;
                break;
            }
        }
    }
    if (x >= 0 && !wasDown) {
        began = screen->nowMs;
        pressed = 0;
        if (hover && !truth(nodes[hover].v[P_disabled])) {
            int id = pressed = hover;
            pressGen = hoverGen;
            if (def(id).kind != K_HSlider) {
                auto &v = nodes[id].v;
                if (!truth(v[P_toggle_mode]))
                    v[P_button_pressed] = boolean(true);
                emit(id, S_button_down, {});
                if (held(id) && v[P_action_mode].num() == 0)
                    activateButton(id);
            }
        }
    }
    if (pressed && held(pressed)) {
        int id = pressed;
        auto &v = nodes[id].v;
        if (def(id).kind == K_HSlider) {
            if (x >= 0) {
                auto box = last[id].box;
                int h = box.b - box.y;
#if WITH_SLIDER_SKINS
                int grabber = sliderSkins[sliderIndex[id]].grabber[0];
                if (grabber >= 0)
                    h = width(images[grabber].w);
#endif
                int span = hi(1, box.r - box.x - h);
                float t = float(clamp(x - box.x - h / 2, 0, span)) / span;
                write(node(id), P_value,
                      number(v[P_min_value].real() + t * (v[P_max_value].real() - v[P_min_value].real())));
            }
        } else if (x < 0) {
            if (hovered(id)) {
                int button = screen->nowMs - began >= 450 ? 2 : 1;
                emit(id, S_gui_input, {{EVENT, button}});
                if (held(id) && v[P_action_mode].num() != 0)
                    activateButton(id);
            }
            if (held(id))
                endPress(id);
        } else if (!truth(v[P_toggle_mode]))
            v[P_button_pressed] = boolean(hovered(id));
    }
    if (x < 0) {
        // Sem o dedo não há ponteiro: o alvo da soltura já foi lido acima, e o
        // destaque interno acaba com ele em qualquer estado do botão.
        pressed = hover = 0;
    }
    wasDown = x >= 0;
}
#if WITH_CONTACTS
#include "contacts.h"
#endif
void step(float dt, bool physics) {
    int end = high;
#if WITH_SPACE
    const auto &slots = tickSlots[physics];
    for (int id = slots.next(1, end); id <= end && !error; id = slots.next(id + 1, end)) {
#else
    for (int id = 1; id <= end && !error; id++) {
#endif
        Node &n = nodes[id];
        if (n.queued || !canProcess(id))
            continue;
#if WITH_PROCESS_FLAGS
        if (n.callbacks & (1u << physics))
#elif WITH_SPACE
        if (scriptTicks[n.script] & (1u << physics))
#else
        if (n.script)
#endif
            invoke(node(id), physics ? H_physics : H_process, {number(dt)});
        if (n.animation.t && physics == bool(def(id).animationPhysics)) {
            float previous = n.at;
            n.at += dt;
            animate(id, str(n.animation), n.at, previous);
#if WITH_CLIP_QUEUE
            float endTime = clipEnd(n.def,str(n.animation));
            if (endTime >= 0 && n.at >= endTime) {
                V &queue=n.v[P_queued_clips];
                int next=n.v[P_next_clip].num();
                n.at=0;
                if (queue.t && next<length(queue)) {
                    n.animation=at(queue,next);
                    n.v[P_next_clip]=integer(next+1);
                    animate(id,str(n.animation),0,-1);
                } else {
                    n.animation=queue=n.v[P_next_clip]={};
                    if (def(id).kind != K_Timer)
                        scheduleScript(id, n.script);
                }
            }
#endif
        }
        if (def(id).kind == K_Timer && physics == bool(def(id).animationPhysics) && !truth(n.v[P_paused]) &&
            n.v[P_time_left].real() > 0) {
            float time = n.v[P_time_left].real() - dt;
            if (time <= 0) {
                n.v[P_time_left] = number(def(id).oneShot ? 0 : time + n.v[P_wait_time].real());
                emit(id, S_timeout, {});
            } else
                n.v[P_time_left] = number(time);
        }
    }
}
#if WITH_AREAS
// Direct calls to C3D's existing CLRN physics kernel. No VM or second module.
int areas[30], areaCount;
void areasStep() {
    auto fixed = [](float f) { return int32_t(f * 65536.f); };
    physicsWorld(nullptr, 0, TICKS);
    areaCount = 0;
    for (int id = 1; id <= high; id++) {
        auto &n = nodes[id];
        auto &d = def(id);
        if (d.kind != K_Area2D || !n.inside || n.queued)
            continue;
        if (areaCount == 30) {
            fail(52);
            return;
        }
        areas[areaCount] = id;
        int key = (areaCount++) << 8;
        auto call = [&](int op, int32_t v) {
            if (physicsWorld(nullptr, key + op, v) != 1)
                fail(53);
        };
        call(1, 1 + 2 * d.monitorable);
#if WITH_PHYSICS_MODES
        // Keep the slot stable so overlap masks still refer to the same peers.
        if (effectiveMode(id) == Disabled && n.v[P_disable_mode].num() == Remove)
            continue;
#endif
        for (int i = n.first; i; i = nodes[i].next)
            if (def(i).kind == K_CollisionShape2D && !truth(nodes[i].v[P_disabled])) {
                auto &s = def(i);
                V local = nodes[i].v[P_position];
                call(2, 0);
                call(3, fixed(local.x));
                call(4, fixed(local.y));
                call(5, fixed(s.hx));
                call(6, fixed(s.hy));
                call(7, fixed(s.radius));
                call(8, 1 << 30);
                call(10, d.layer);
                call(11, d.mask);
            }
        float x = 0, y = 0;
        for (int p = id; p; p = nodes[p].parent) {
            x += nodes[p].v[P_position].x;
            y += nodes[p].v[P_position].y;
        }
        call(15, 1 << 30);
        call(12, fixed(x));
        call(13, fixed(y));
    }
    for (int i = 0; i < areaCount; i++) {
        int id = areas[i];
        auto &n = nodes[id];
        uint32_t mask = def(id).monitor ? physicsWorld(nullptr, (i << 8) + 23, 0) : 0;
        uint32_t delta = mask ^ n.overlaps;
        n.overlaps = mask;
        for (int j = 0; j < areaCount; j++)
            if (delta & (1u << j))
                emit(id, mask & (1u << j) ? S_area_entered : S_area_exited, {node(areas[j])});
    }
}
#endif
bool started;
float accumulator;
bool padDown[sizeof(pads) / sizeof(*pads)];
void tick() {
    budget = 250000;
    screen->left = screen->top = screen->right = screen->bottom = 0;
    dirty = {SX, SY, 0, 0};
#if WITH_COMPOSITION
    bool hadWorld = worldActive;
#endif
    bool releaseEvent = wasDown && screen->touchX < 0;
    if (!started) {
        seed = SEED ? SEED : 1 + (screen->nowMs % 2147483646u);
        ox = (SX - width(WIDTH)) / 2;
        oy = (SY - width(HEIGHT)) / 2;
#if WITH_SPACE
        if (!unpackBlock(uiData, sizeof uiData, atlas, sizeof atlas)) {
            fail(77);
            return;
        }
#else
        int pos = 0;
        for (uint32_t run : packed)
            for (int i = run >> 16; i-- > 0;)
                atlas[pos++] = pixel(run);
#endif
        if (!unpackBlock(uiMasks, sizeof uiMasks, coverage, sizeof coverage)) {
            fail(87);
            return;
        }
        boot();
#if WITH_DEFERRED
        // O Godot roda o que _ready adiou antes do _process do quadro seguinte;
        // o primeiro tick do APP1 já junta os dois, então esvazia a fila aqui.
        flushDeferred();
#endif
        started = true;
        dirty = {0, 0, SX, SY};
    }
#if WITH_CONTACTS
    contacts();
#elif WORLD_ONLY
    // Touch pads sample the frame directly. Preserve the release edge for GC.
    wasDown = screen->touchX >= 0;
#else
    pointerInput(screen->touchX, screen->touchY);
#endif
    float dt = lo(200, screen->deltaMs) * .001f;
#if WITH_SPACE
    if (dt > float(MAX_STEPS) / TICKS)
        dt = float(MAX_STEPS) / TICKS;
#endif
#if WITH_PAD_EDGES || WITH_PAD_EVENTS
    for (unsigned slot : padActions) {
#if WITH_PAD_EDGES
        updateAction(slot);
#endif
#if WITH_PAD_EVENTS
        bool down = padStrength(actionMap[slot].name);
        if (actionState[slot].padDown != down) {
            actionState[slot].padDown = down;
            sendActionEvent(text(actionMap[slot].name), down);
        }
#endif
    }
#endif
    // The SceneTree clock continues while the physics servers are paused.
    accumulator += dt;
    for (int k = 0; accumulator >= 1.f / TICKS && k < MAX_STEPS; k++) {
#if WITH_ACTION_EDGES
        beginPhysicsInput();
#endif
#if WITH_RAY_QUERIES
        // Reclaim transient dictionaries between substeps, never during
        // a script call. Retained hits and query objects remain reachable.
        if (cursor > MAX_VALUES / 2 || handle > MAX_ARRAYS / 2)
            collect();
#endif
#if WITH_SPACE
        if (!treePaused) notifyContacts();
#endif
#if WITH_FRAMES
        resumeFrames(PhysicsFrame);
#endif
        step(1.f / TICKS, true);
#if WITH_FRAMES
        resumeFrames(PhysicsTimeout, 1.f / TICKS);
#endif
        if (!treePaused) {
#if WITH_SPACE
#if APP_PROFILE
        auto startPhysics = screen->micros();
#endif
        simulate(k + 1 == MAX_STEPS || accumulator - 1.f / TICKS < 1.f / TICKS);
#if TRAIL_COUNT
        advanceTrails();
#endif
#if APP_PROFILE
        ++stats.steps;
        stats.physics += screen->micros() - startPhysics;
#endif
#endif
#if WITH_AREAS
        areasStep();
#endif
        }
#if WITH_ACTION_EDGES
        inPhysicsStep = false;
#endif
        accumulator -= 1.f / TICKS;
    }
#if WITH_FRAMES
    resumeFrames(ProcessFrame);
#endif
    step(dt, false);
#if WITH_FRAMES
    resumeFrames(IdleTimeout, dt);
#endif
#if WITH_TWEENS
    advanceTweens(dt);
#endif
#if WITH_DEFERRED
    flushDeferred();
#endif
    flush();
#if WITH_COMPOSITION
    if (hadWorld != worldActive)
        dirty = {0, 0, SX, SY};
#if WITH_AUDIO
    // Close the last voice before rebuilding the menu. A full repaint can
    // take longer than the remaining PCM queue.
    if (hadWorld && !worldActive && !error && soundOpen) soundTick();
#endif
#endif
    if (nextScene) {
        change(nextScene);
        dirty = {0, 0, SX, SY};
    }
    if (error || quit)
        return;
#if !WORLD_ONLY
    count = 0;
#if WITH_COMPOSITION
    int canvasRoot = viewportRoot;
#else
    int canvasRoot = root;
#endif
#if WITH_LAYOUT
    if (needsSort) {
        needsSort = false;
#if WITH_FLOW
        paragraph.owner = 0;
#endif
        sortControls(canvasRoot);
    }
#endif
    layout(canvasRoot, 0, 0, true);
    for (int i = 1; i <= MAX_NODES; i++)
        if (!nodes[i].inside && last[i].active) {
            damage(paintedBounds(last[i]));
            last[i] = {};
        }
#endif
#if WITH_ACTION_EDGES
    for (auto &s : actionState) s.process = 0;
#endif
    for (int i = 0; pads[i].w; ++i) {
        const auto &p = pads[i];
        bool down = touchZone(p);
        if (padDown[i] != down) {
            damage({p.x - 44, p.y - 44, p.x + 44, p.y + 48});
            padDown[i] = down;
        }
    }
    dirty.x = clamp(dirty.x, 0, SX);
    dirty.y = clamp(dirty.y, 0, SY);
    dirty.r = clamp(dirty.r, 0, SX);
    dirty.b = clamp(dirty.b, 0, SY);
#if WITH_SPACE
    uint16_t *savedPixels = screen->pixels;
    int32_t savedStride = screen->stride;
    bool directVideo = false;
    if (worldActive) {
#ifdef CELER_APP_VIDEO_V1
        static Rect otherUiDirty{SX, SY, 0, 0};
        if (screen->bytes >= sizeof(CelerAppFrameVideo)) {
            auto *video = reinterpret_cast<CelerAppFrameVideo *>(screen);
            if (video->videoAbi == CELER_APP_VIDEO_V1 && video->acquireFb) {
                int32_t dstStride = 0;
                uint32_t directFlags = 0;
                uint16_t *back = video->acquireFb(video->videoCtx, &dstStride, &directFlags);
                if (back) {
                    directVideo = true;
                    screen->pixels = back;
                    screen->stride = dstStride;
                    Rect frameUiDirty = dirty;
                    if (!(directFlags & CELER_APP_VIDEO_RETAINED))
                        dirty = {0, 0, SX, SY};
                    else
                        damage(otherUiDirty);
                    otherUiDirty = frameUiDirty;
                    video->videoFlags = directFlags;
                }
            }
        }
#endif
#if APP_PROFILE
        auto startRaster = screen->micros();
#endif
#if WITH_PARTICLES
        if (advanceParticles(dt)) dirty={0,0,SX,SY};
#endif
#if WITH_BILLBOARDS && BILLBOARD_SCALE == 1
        dirty = {0,0,SX,SY};
#endif
#if WITH_LABEL3
        updateTextDamage();
#endif
        int rect[] = {dirty.x, dirty.y, dirty.r, dirty.b};
        drawWorld(rect);
        dirty = {rect[0], rect[1], rect[2], rect[3]};
#if APP_PROFILE
        stats.raster += screen->micros() - startRaster;
#endif
    }
#endif
#if !WITH_SPACE && defined(CELER_APP_VIDEO_V1)
    // 2D: desenhar direto no back buffer do painel e trocar em vez de copiar.
    static Rect otherUiDirty{SX, SY, 0, 0};
    bool directVideo = false;
    uint16_t *savedPixels = screen->pixels;
    int32_t savedStride = screen->stride;
    if (dirty.x < dirty.r && dirty.y < dirty.b && screen->bytes >= sizeof(CelerAppFrameVideo)) {
        auto *video = reinterpret_cast<CelerAppFrameVideo *>(screen);
        if (video->videoAbi == CELER_APP_VIDEO_V1 && video->acquireFb) {
            int32_t dstStride = 0;
            uint32_t directFlags = 0;
            uint16_t *back = video->acquireFb(video->videoCtx, &dstStride, &directFlags);
            if (back) {
                directVideo = true;
                screen->pixels = back;
                screen->stride = dstStride;
                Rect frameUiDirty = dirty;
                if (!(directFlags & CELER_APP_VIDEO_RETAINED))
                    dirty = {0, 0, SX, SY};
                else
                    damage(otherUiDirty);
                otherUiDirty = frameUiDirty;
                video->videoFlags = directFlags;
            }
        }
    }
#endif
    if (dirty.x < dirty.r && dirty.y < dirty.b) {
#if WITH_SPACE && APP_PROFILE
        auto startUI = screen->micros();
#endif
#if WITH_SPACE
        if (!worldActive)
#endif
        {
            fill(0, 0, SX, SY, 0);
            fill(ox, oy, width(WIDTH), width(HEIGHT), BACKGROUND);
        }
#if WITH_PARTICLES
        if (worldActive) drawParticles();
#endif
#if WITH_BILLBOARDS && BILLBOARD_SCALE == 1
        if (worldActive) drawBillboards(screen->pixels);
#endif
#if WITH_LABEL3
        if (worldActive) drawWorldText();
#endif
#if !WORLD_ONLY
        Rect full = dirty;
        for (int i = 0; i < count; i++) {
            dirty = clipped(order[i], full);
            if (dirty.x < dirty.r && dirty.y < dirty.b
#if WITH_SPACE
                && (!directVideo || rasterTouched(dirty.x, dirty.y, dirty.r, dirty.b))
#endif
            )
                paint(order[i]);
        }
        dirty = full;
#endif
#if WITH_SPACE
        if (worldActive)
#endif
            for (const auto &pad : pads)
                if (pad.w)
                    drawPad(pad);
        screen->left = dirty.x;
        screen->top = dirty.y;
        screen->right = dirty.r;
        screen->bottom = dirty.b;
#if WITH_SPACE && APP_PROFILE
        stats.ui += screen->micros() - startUI;
#endif
    }
#if WITH_SPACE && defined(CELER_APP_VIDEO_V1)
    if (directVideo) {
        auto *video = reinterpret_cast<CelerAppFrameVideo *>(screen);
        screen->pixels = savedPixels;
        screen->stride = savedStride;
        video->videoFlags = CELER_APP_VIDEO_SWAP | CELER_APP_VIDEO_PIPELINE;
    }
#endif
#if !WITH_SPACE && defined(CELER_APP_VIDEO_V1)
    if (directVideo) {
        auto *video = reinterpret_cast<CelerAppFrameVideo *>(screen);
        screen->pixels = savedPixels;
        screen->stride = savedStride;
        video->videoFlags = CELER_APP_VIDEO_SWAP | CELER_APP_VIDEO_PIPELINE;
    }
#endif
#if WITH_POST_DRAW
    // Keep the just-painted frame intact for the presenter. A callback
    // can populate a new scene, which will be drawn on the next tick.
    if (!error)
        resumeFrames(PostDraw);
#endif
    if (handle || releaseEvent || changed) {
        collect();
        changed = false;
    }
}
extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    if (!frame || frame->abi != CELER_APP_V1 || frame->bytes < sizeof(CelerAppFrame) || frame->width != SX ||
        frame->height != SY || frame->stride < SX || !frame->pixels)
        return 100;
    screen = frame;
#ifdef C3D_SD_ASSETS
    if (frame->bytes < sizeof(CelerAppFrameAssets) ||
        reinterpret_cast<CelerAppFrameAssets *>(frame)->assetAbi != CELER_APP_ASSETS_V1 ||
        !reinterpret_cast<CelerAppFrameAssets *>(frame)->loadAsset) {
        if (frame->log) frame->log("APP1: firmware sem suporte a assets.bin");
        return 101;
    }
#endif
    bool report = !started || (wasDown && screen->touchX < 0);
    int64_t begin = (report || APP_PROFILE) ? frame->micros() : 0;
#if APP_PROFILE
    if (stats.frames && frame->nowMs - stats.start >= 3000)
        stats.report(frame->nowMs - stats.start);
    if (!stats.frames)
        stats.start = frame->nowMs;
    bool wasPlaying = worldActive;
#endif
    tick();
#if WITH_AUDIO
    if (!error) soundTick();
#endif
#if APP_PROFILE
    if (wasPlaying && worldActive && !error) {
#if WITH_CHARACTER
        if (report || !stats.frames)
            reportMotion();
#endif
#if WITH_VEHICLES
        if (report || !stats.frames)
            reportVehicle();
#endif
        if (frame->right > frame->left && frame->bottom > frame->top) {
            ++stats.painted;
            if (frame->right - frame->left < SX || frame->bottom - frame->top < SY)
                ++stats.partial;
        }
        ++stats.frames;
        stats.total += frame->micros() - begin;
    } else {
        stats = {};
    }
#endif
    if (report || error) {
        Buffer b{};
        b.put("nodes=");
        b.digits(high);
        b.put(" tick_us=");
        b.digits(int(frame->micros() - begin));
        b.put(" error=");
        b.digits(error);
        frame->log(b.b);
    }
    return error ? error : quit ? 1 : 0;
}
