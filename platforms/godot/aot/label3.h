// Label3D: project the two local axes and sample the
// same packed glyph coverage as Control. Keep the previous scanlines dirty
// so moving, hidden and freed labels leave no traces on the retained frame.
extern "C" bool projectOverlay(float, float, float, float *);
extern "C" float overlayFocal();
static int textTop = SY, textBottom;

void updateTextDamage() {
    if (textTop < textBottom)
        damage({0, textTop, SX, textBottom});
    textTop = SY;
    textBottom = 0;
}

struct TextPlane {
    float x, y, ax, ay, bx, by, inverse;
    bool linear;
    float depth = 0, dx = 0, dy = 0, fade = 1;
    bool visibleAt(int i, int j) const {
        return !depth || depth + dx*(i+.5f-x) + dy*(j+.5f-y) <= overlaySurface(i,j);
    }

    // Adjacent glyphs share the packed byte stream. Outside the glyph the
    // coverage must be zero, even at the start and end of an odd-width row.
    static int texel(const Glyph &g, int u, int v) {
        if (unsigned(u) >= g.w || unsigned(v) >= g.h) return 0;
        int pos = 2*g.offset + v*g.w + u;
        return (coverage[pos >> 1] >> (4*(pos & 1))) & 15;
    }

    int sample(const Glyph &g, float u, float v) const {
        if (!linear)
            return u < 0 || v < 0 ? 0 : texel(g, int(u), int(v));
        if (u < -.5f || v < -.5f || u >= g.w+.5f || v >= g.h+.5f) return 0;
        // Texel centers are at i + 0.5. Use four fractional bits per axis.
        int a = int((u+.5f)*16), b = int((v+.5f)*16);
        int i = (a >> 4)-1, j = (b >> 4)-1;
        a &= 15;
        b &= 15;
        int top = (16-a)*texel(g,i,j) + a*texel(g,i+1,j);
        int bottom = (16-a)*texel(g,i,j+1) + a*texel(g,i+1,j+1);
        return ((16-b)*top + b*bottom + 128) >> 8;
    }

    // For a billboard each column has one horizontal coordinate for the
    // whole glyph. Interpolate the two packed rows vertically first, keeping
    // all four fractional bits until the final horizontal interpolation.
    void billboard(const Glyph &g, float left, float top, int paint,
                   int l, int r, int t, int b) const {
        static uint16_t columns[256];
        static uint8_t line[258];
        float u = ((l+.5f-x)*by)*inverse-left;
        for (int i=l; i<r; ++i, u+=by*inverse)
            columns[i-l] = u < -.5f || u >= g.w+.5f ? 0 : int((u+.5f)*16);
        line[0] = line[g.w+1] = 0;
        for (int j=t; j<b; ++j) {
            float v = ((j+.5f-y)*ax)*inverse-top;
            if (v < -.5f || v >= g.h+.5f) continue;
            int q = int((v+.5f)*16), sy = (q >> 4)-1, f = q & 15;
            for (int k=0; k<g.w; ++k)
                line[k+1] = (16-f)*texel(g,k,sy) + f*texel(g,k,sy+1);
            auto *row = screen->pixels + j * screen->stride;
            for (int i=l; i<r; ++i) {
                int p = columns[i-l], sx = p >> 4, a = p & 15;
                int opacity = ((16-a)*line[sx] + a*line[sx+1] + 128) >> 8;
                if (opacity && visibleAt(i,j)) blend(row[i], paint, (opacity*(paint>>16)+7)/15);
            }
        }
    }

    void glyph(const Glyph &g, float left, float top, int paint) const {
        if (!g.w || !g.h || !(paint >> 16)) return;
        paint = (paint & 65535) | (roundToInt((paint >> 16)*fade) << 16);
        float cx = left + g.w * .5f, cy = top + g.h * .5f;
        float px = x + ax * cx + bx * cy, py = y + ay * cx + by * cy;
        float w = (__builtin_fabsf(ax)*(g.w+linear) + __builtin_fabsf(bx)*(g.h+linear))*.5f;
        float h = (__builtin_fabsf(ay)*(g.w+linear) + __builtin_fabsf(by)*(g.h+linear))*.5f;
        if (px+w<0 || py+h<0 || px-w>=SX || py-h>=SY) return;
        int l = px-w>0 ? int(px-w) : 0, r = px+w<SX ? int(px+w)+1 : SX;
        int t = py-h>0 ? int(py-h) : 0, b = py+h<SY ? int(py+h)+1 : SY;
        textTop = lo(textTop, t);
        textBottom = hi(textBottom, b);
        if (linear && !ay && !bx && r-l <= 256 && g.w <= 256 && 2*(r-l) >= g.w) {
            billboard(g, left, top, paint, l, r, t, b);
            return;
        }
        for (int j=t; j<b; ++j) {
            auto row = screen->pixels + j * screen->stride;
            float dx = l+.5f-x, dy = j+.5f-y;
            float u = (dx*by-dy*bx)*inverse-left;
            float v = (dy*ax-dx*ay)*inverse-top;
            for (int i=l; i<r; ++i, u+=by*inverse, v-=ay*inverse) {
                int a = sample(g,u,v);
                if (a && visibleAt(i,j)) blend(row[i], paint, (a*(paint>>16)+7)/15);
            }
        }
    }
};

bool projectText(const WorldText &info, V p, TextPlane &plane) {
    float o[3];
    if (!projectOverlay(p.x,p.y,p.z,o)) return false;
    float fade = overlayFade(info.overlay, p);
    if (fade <= 0) return false;
    float zx = 0, zy = 0;
    float unit = basisScale(p) * info.pitch;
    // Fixed size cancels view depth but preserves the camera's field of view.
    if (info.billboard) {
        float size = unit * (info.fixed ? overlayFocal() : o[2]);
        plane = {o[0],o[1],size,0,0,size,0,info.linear};
    } else {
        if (info.fixed) unit *= overlayFocal() / o[2];
        V rotation = vec3(p.rx,p.ry,p.rz);
        V right = rotate(vec3(unit,0,0),rotation);
        V down = rotate(vec3(0,-unit,0),rotation);
        float a[3], b[3];
        if (!projectOverlay(p.x+right.x,p.y+right.y,p.z+right.z,a) ||
            !projectOverlay(p.x+down.x,p.y+down.y,p.z+down.z,b)) return false;
        if (info.overlay.depth) {
            zx = overlayFocal()*(1.f/a[2]-1.f/o[2]);
            zy = overlayFocal()*(1.f/b[2]-1.f/o[2]);
        }
        plane = {o[0],o[1],a[0]-o[0],a[1]-o[1],b[0]-o[0],b[1]-o[1],0,info.linear};
    }
    float det = plane.ax*plane.by-plane.ay*plane.bx;
    if (__builtin_fabsf(det)<.0001f || (!info.both && det<0)) return false;
    plane.inverse = 1.f/det;
    plane.depth = info.overlay.depth ? overlayFocal()/o[2] : 0;
    plane.dx = (zx*plane.by - zy*plane.ay)*plane.inverse;
    plane.dy = (zy*plane.ax - zx*plane.bx)*plane.inverse;
    plane.fade = fade;
    return true;
}

void drawWorldText() {
    // Draw nested parallax layers before their foreground caption.
    for (int id=high; id>0; --id) {
        if (!nodes[id].inside || !nodes[id].def || def(id).kind!=K_Label3D) continue;
        int parent = id;
        while (parent && truth(nodes[parent].v[P_visible]) && !nodes[parent].queued)
            parent = nodes[parent].parent;
        if (parent) continue;
        const auto &n = nodes[id];
        const auto &style = widgets[widgetIndex[n.def]];
        if (!style.face || !n.v[P_text].t) continue;
        const auto &font = faces[style.face];
        const auto &d = def(id);
        const WorldText *info = labels3;
        while (info->def != n.def) ++info;
        TextPlane plane;
        if (!projectText(*info,transformAt(id,true),plane)) continue;
        const char *s = str(n.v[P_text]);
        float y = -info->y - lines(s)*font.height*(d.valign==1?.5f:d.valign==2?1.f:0.f);
        while (*s) {
            float x = info->x - textWidth(s,font,d.upper)*(d.align==1?.5f:d.align==2?1.f:0.f);
            while (*s && *s!='\n') {
                const auto &g = nextGlyph(s,font,d.upper);
                float u = x+g.x, v = y+g.y;
                if (style.outline && style.stroke) {
                    int k = style.outline;
                    plane.glyph(g,u-k,v,style.stroke);
                    plane.glyph(g,u+k,v,style.stroke);
                    plane.glyph(g,u,v-k,style.stroke);
                    plane.glyph(g,u,v+k,style.stroke);
                }
                plane.glyph(g,u,v,style.ink[0]);
                x += g.advance/16.f;
            }
            if (*s) ++s;
            y += font.height;
        }
    }
}
