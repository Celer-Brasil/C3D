// A scrollbar occupies the gutter of its ScrollContainer. Neither the
// track nor the thumb is a game node or consumes a script slot.
struct BarRects {
    Rect track, grip;
    int travel, limit;
};
int gripAxis = -1, gripOwner, gripGeneration;
BarRects barRects(int id, int axis) {
    auto &view = views[id];
    auto &m = metricsFor(id);
    Rect r = last[id].box;
    if (!view.shown[axis] || !view.room[axis])
        return {};
    r.x += width(m.pad[0]);
    r.y += width(m.pad[1]);
    r.r -= width(m.pad[2]);
    r.b -= width(m.pad[3]);
    Rect track = r;
    if (axis) {
        track.x = r.r - width(view.inset[1]);
        track.b -= width(view.inset[0]);
    } else {
        track.y = r.b - width(view.inset[0]);
        track.r -= width(view.inset[1]);
    }
    int length = axis ? track.b - track.y : track.r - track.x;
    if (length <= 0)
        return {};
    int limit = view.extent[axis] - view.room[axis];
    int size = clamp(roundToInt(float(length) * view.room[axis] / view.extent[axis]),
                     lo(length, hi(1, width(view.inset[axis]))), length);
    int offset = nodes[id].v[axis ? P_scroll_vertical : P_scroll_horizontal].num();
    int pos = limit ? roundToInt(float(length - size) * offset / limit) : 0;
    Rect grip = track;
    if (axis) {
        grip.y += pos;
        grip.b = grip.y + size;
    } else {
        grip.x += pos;
        grip.r = grip.x + size;
    }
    return {track, grip, length - size, limit};
}
void drawScroll(int id) {
    for (int axis = 0; axis < 2; ++axis) {
        auto bar = barRects(id, axis);
        if (bar.track.r <= bar.track.x || bar.track.b <= bar.track.y)
            continue;
        const auto &skin = skinFor(id, axis);
        flatBox(bar.track, styles[skin.track]);
        bool down = gripAxis == axis && gripOwner == id && gripGeneration == nodes[id].gen;
        flatBox(bar.grip, styles[down ? skin.down : skin.grip]);
    }
}
