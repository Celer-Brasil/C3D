// Measure from the leaves, then allocate from the root. One scratch axis is
// reused by every container, including nested boxes and grids.
struct Track {
    int minimum, offset, size;
    float weight;
};
Track tracks[MAX_NODES + 1];
int required[MAX_NODES + 1][2];

const Metrics &metricsFor(int id) {
    return metrics[metricIndex[nodes[id].def]];
}
bool participates(int id) {
    return metricIndex[nodes[id].def] && truth(nodes[id].v[P_visible]) && !nodes[id].queued;
}
int axisFlags(int id, int axis) {
    return nodes[id].v[axis ? P_size_flags_vertical : P_size_flags_horizontal].num();
}
int naturalWidth(const char *s, const Face &f, bool upper) {
    int result = 0;
    while (*s) {
        result = hi(result, textWidth(s, f, upper));
        while (*s && *s != '\n')
            ++s;
        if (*s)
            ++s;
    }
    return result;
}
int intrinsic(int id, int axis) {
    auto &d = def(id);
    auto &m = metricsFor(id);
    int result = m.min[axis];
#if WITH_NINE_PATCH
    if (d.kind == K_NinePatchRect) {
        auto &margins = nodes[id].v;
        return hi(0, margins[P_patch_margin_left + axis].num() + margins[P_patch_margin_left + axis + 2].num());
    }
#endif
#if WITH_TEXTURE_RECTS
    if (d.kind == K_TextureRect && d.image >= 0) {
        auto &im = images[d.image];
        auto &size = nodes[id].v[P_size];
        switch (nodes[id].v[P_expand_mode].num()) {
        case 0: return axis ? im.h : im.w;
        case 2: return axis ? 0 : roundToInt(size.y);
        case 3: return axis ? 0 : roundToInt(size.y * im.w / im.h);
        case 4: return axis ? roundToInt(size.x) : 0;
        case 5: return axis ? roundToInt(size.x * im.h / im.w) : 0;
        default: return 0;
        }
    }
#endif
    if (d.kind == K_Label || textButton(d.kind)) {
        int face = widgets[widgetIndex[nodes[id].def]].face;
#if WITH_FLOW
        if (face && nodes[id].v[P_autowrap_mode].num())
            return axis ? flowHeight(id, labelLines(id)) : 1;
#endif
        const char *before = initialText + m.caption, *now = str(nodes[id].v[P_text]);
        if (face && !same(before, now)) {
            auto &f = faces[face];
            if (axis) {
                int rows = lines(now) - lines(before);
#ifdef WITH_LINE_METRICS
                const auto &metrics = lineMetrics[nodes[id].def];
                if (metrics.height)
                    return hi(0, result + rows * hi(1, metrics.height + metrics.gap));
#endif
                result += roundToInt(rows * f.height / Z);
            } else {
                int delta = naturalWidth(now, f, d.upper) - naturalWidth(before, f, d.upper);
                result += roundToInt(delta / Z);
            }
        }
    }
    return hi(0, result);
}
int trackIndex(int kind, int axis, int index, int columns) {
    if (kind == K_GridContainer)
        return axis ? index / columns : index % columns;
    if (kind == (axis ? K_VBoxContainer : K_HBoxContainer))
        return index;
    return 0;
}
int buildTracks(int id, int axis) {
    int kind = def(id).kind, columns = hi(1, nodes[id].v[P_columns].num());
    int count = 0, index = 0;
    for (int ch = nodes[id].first; ch; ch = nodes[ch].next) {
        if (!participates(ch))
            continue;
        int k = trackIndex(kind, axis, index++, columns);
        if (k == count)
            tracks[count++] = {};
        auto &t = tracks[k];
        t.minimum = hi(t.minimum, required[ch][axis]);
        if (axisFlags(ch, axis) & 2)
            t.weight = kind == K_GridContainer ? 1.f : nodes[ch].v[P_size_flags_stretch_ratio].real();
    }
    return count;
}
bool isContainer(int kind) {
    return kind == K_GridContainer || kind == K_HBoxContainer || kind == K_VBoxContainer ||
           kind == K_MarginContainer || kind == K_CenterContainer || kind == K_PanelContainer;
}
int separation(int kind, int axis, const Metrics &m) {
    return kind == K_GridContainer || kind == (axis ? K_VBoxContainer : K_HBoxContainer) ? m.gap[axis] : 0;
}
void measureControl(int id) {
    for (int ch = nodes[id].first; ch; ch = nodes[ch].next)
        measureControl(ch);
    if (!metricIndex[nodes[id].def])
        return;
    int kind = def(id).kind;
    auto &m = metricsFor(id);
    auto custom = nodes[id].v[P_custom_minimum_size];
    for (int axis = 0; axis < 2; axis++) {
        int result;
        if (isContainer(kind)) {
            int count = buildTracks(id, axis);
            result = m.pad[axis] + m.pad[axis + 2] + hi(0, count - 1) * separation(kind, axis, m);
            for (int i = 0; i < count; ++i)
                result += tracks[i].minimum;
        } else
            result = intrinsic(id, axis);
        required[id][axis] = hi(result, roundToInt(axis ? custom.y : custom.x));
    }
}
V minimumSize(int id) {
    measureControl(id);
    return vec(required[id][0], required[id][1]);
}
// Redistribute if a child's share would violate its minimum. In a grid
// all expanding tracks share equally, regardless of child stretch ratios.
int distribute(int count, int available, bool grid) {
    float total = 0;
    for (int i = 0; i < count; ++i) {
        auto &t = tracks[i];
        t.size = t.minimum;
        if (t.weight > 0)
            total += t.weight;
        else
            available -= t.minimum;
    }
    bool retry = true;
    while (retry && total > 0) {
        retry = false;
        for (int i = 0; i < count; ++i) {
            auto &t = tracks[i];
            if (t.weight > 0 && available * t.weight < t.minimum * total) {
                total -= t.weight;
                t.weight = 0;
                available -= t.minimum;
                retry = true;
            }
        }
    }
    if (total <= 0)
        return hi(available, 0);
    int assigned = 0, last = -1;
    float carry = 0;
    int remainder = grid ? available % int(total) : 0;
    for (int i = 0; i < count; ++i) {
        auto &t = tracks[i];
        if (t.weight <= 0)
            continue;
        last = i;
        if (grid)
            t.size = available / int(total) + (remainder-- > 0);
        else {
            float share = available * t.weight / total + carry;
            t.size = int(share);
            carry = share - t.size;
        }
        assigned += t.size;
    }
    if (last >= 0)
        tracks[last].size += available - assigned;
    return 0;
}
void arrangeAxis(int id, int axis) {
    int kind = def(id).kind;
    int count = buildTracks(id, axis);
    if (!count)
        return;
    auto &m = metricsFor(id);
    int gap = separation(kind, axis, m);
    V size = nodes[id].v[P_size];
    int extent = hi(required[id][axis], roundToInt(axis ? size.y : size.x));
    int available = extent - m.pad[axis] - m.pad[axis + 2] - (count - 1) * gap;
    bool grid = kind == K_GridContainer, box = kind == (axis ? K_VBoxContainer : K_HBoxContainer);
    int offset = m.pad[axis];
    if (grid || box) {
        int slack = distribute(count, available, grid);
        offset += slack * m.alignment / 2;
    } else
        tracks[0].size = available;
    for (int i = 0; i < count; ++i) {
        tracks[i].offset = offset;
        offset += tracks[i].size + gap;
    }
    int index = 0, columns = hi(1, nodes[id].v[P_columns].num());
    for (int ch = nodes[id].first; ch; ch = nodes[ch].next) {
        if (!participates(ch))
            continue;
        auto &t = tracks[trackIndex(kind, axis, index++, columns)];
        int flags = kind == K_CenterContainer ? 4 : axisFlags(ch, axis);
        int span = (flags & 1) ? t.size : required[ch][axis];
        int rest = t.size - span;
        int origin = t.offset + ((flags & 8) ? rest : (flags & 4) ? rest / 2 : 0);
        auto &v = nodes[ch].v;
        (axis ? v[P_position].y : v[P_position].x) = origin;
        (axis ? v[P_size].y : v[P_size].x) = span;
    }
}
#if WITH_SCROLL
struct ScrollView {
    int extent[2], room[2], inset[2], offset[2];
    bool shown[2], repaint;
};
ScrollView views[MAX_NODES + 1];
const ScrollSkin &skinFor(int id, int axis) {
    return scrollSkins[scrollSkinIndex[nodes[id].def]][axis];
}
void positionScroll(int id);
void arrangeScroll(int id) {
    const auto &m = metricsFor(id);
    auto &view = views[id];
    auto &v = nodes[id].v;
    view = {};
    // A vertical bar can force a horizontal bar, and vice versa. A reserved
    // gutter consumes space even when its thumb is hidden.
    for (int pass = 0; pass < 3; ++pass) {
        bool changed = false;
        for (int axis = 0; axis < 2; ++axis) {
            int room = roundToInt(axis ? v[P_size].y : v[P_size].x);
            room = hi(0, room - m.pad[axis] - m.pad[axis + 2] - view.inset[1 - axis]);
            int extent = room;
            for (int ch = nodes[id].first; ch; ch = nodes[ch].next) {
                if (!participates(ch))
                    continue;
                auto &c = nodes[ch].v;
#if WITH_FLOW
                if (axis && c[P_autowrap_mode].num())
                    required[ch][1] = hi(intrinsic(ch, 1), roundToInt(c[P_custom_minimum_size].y));
#endif
                int span = required[ch][axis];
                extent = hi(extent, span);
                if (axisFlags(ch, axis) & 2)
                    span = hi(span, room);
                (axis ? c[P_size].y : c[P_size].x) = span;
            }
            view.extent[axis] = extent;
            view.room[axis] = room;
            int mode = m.scroll[axis];
            view.shown[axis] = mode == 2 || ((mode == 1 || mode == 4) && extent > room);
            int inset = (mode == 4 || view.shown[axis]) ? skinFor(id, axis).thickness : 0;
            changed |= inset != view.inset[axis];
            view.inset[axis] = inset;
        }
        if (!changed)
            break;
    }
    view.repaint = true;
    positionScroll(id);
}
// Scrolling alone changes the origin, not the minimum size or line breaks.
void positionScroll(int id) {
    auto &view = views[id];
    auto &m = metricsFor(id);
    for (int axis = 0; axis < 2; ++axis) {
        V &value = nodes[id].v[axis ? P_scroll_vertical : P_scroll_horizontal];
        int offset = m.scroll[axis] ? clamp(value.num(), 0, view.extent[axis] - view.room[axis]) : 0;
        if (!view.repaint && value.num() == view.offset[axis])
            continue;
        view.repaint |= offset != view.offset[axis];
        view.offset[axis] = offset;
        value = integer(offset);
        for (int ch = nodes[id].first; ch; ch = nodes[ch].next)
            if (participates(ch)) {
                auto &pos = nodes[ch].v[P_position];
                (axis ? pos.y : pos.x) = m.pad[axis] - offset;
            }
    }
}
#endif
#if WITH_FLOW || WITH_TEXTURE_RECTS
bool reflow;
#endif
void arrangeControls(int id) {
#if WITH_NINE_PATCH
    // A free-standing NinePatchRect still has a minimum even without a texture.
    if (def(id).kind == K_NinePatchRect) {
        auto &size = nodes[id].v[P_size];
        if (size.x < required[id][0])
            size.x = required[id][0];
        if (size.y < required[id][1])
            size.y = required[id][1];
    }
#endif
#if WITH_SCROLL
    if (def(id).kind == K_ScrollContainer)
        arrangeScroll(id);
    else
#endif
    if (isContainer(def(id).kind)) {
        auto &size = nodes[id].v[P_size];
        if (size.x < required[id][0])
            size.x = required[id][0];
        if (size.y < required[id][1])
            size.y = required[id][1];
        arrangeAxis(id, 0);
        arrangeAxis(id, 1);
    }
#if WITH_FLOW
    if (nodes[id].v[P_autowrap_mode].num()) {
        auto &v = nodes[id].v;
        int h = hi(intrinsic(id, 1), roundToInt(v[P_custom_minimum_size].y));
        reflow |= h != required[id][1];
    }
#endif
#if WITH_TEXTURE_RECTS
    if (def(id).kind == K_TextureRect) {
        auto &v = nodes[id].v;
        int mode = v[P_expand_mode].num();
        if (mode >= 2) {
            int axis = mode >= 4;
            auto &custom = v[P_custom_minimum_size];
            reflow |= hi(intrinsic(id, axis), roundToInt(axis ? custom.y : custom.x)) != required[id][axis];
        }
    }
#endif
    for (int ch = nodes[id].first; ch; ch = nodes[ch].next)
        arrangeControls(ch);
}
void sortControls(int id) {
#if WITH_FLOW || WITH_TEXTURE_RECTS
    // Wrapped text and aspect-dependent texture minima depend on the
    // other axis allocated by the parent. Bound cyclic dependencies.
    for (int pass = 0; pass < 3; ++pass) {
        reflow = false;
        measureControl(id);
        arrangeControls(id);
        if (!reflow)
            break;
    }
#else
    measureControl(id);
    arrangeControls(id);
#endif
}
