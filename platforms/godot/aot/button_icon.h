// Keep the Control's hit rectangle intact. Only the label uses the remaining
// content area. The theme's icon color must not tint the text or the style.
Rect buttonIcon(int id, const Item &item, const ButtonIcon &icon) {
    Rect r = item.box;
    r.x += icon.margin[0];
    r.y += icon.margin[1];
    r.r -= icon.margin[2];
    r.b -= icon.margin[3];
    const Image &im = images[item.image];
    int w = width(im.w), h = width(im.h);
    int available = r.r - r.x, height = r.b - r.y;
    if (available <= 0 || height <= 0 || w <= 0 || h <= 0)
        return r;
    bool beside = icon.x != 1 && item.caption;
    if (icon.expand) {
        auto face = widgets[widgetIndex[item.def]].face;
        if (beside && face)
            available -= textWidth(str(nodes[id].v[P_text]), faces[face], def(id).upper) + icon.gap;
        w = lo(available, roundToInt(float(height) * im.w / im.h));
    }
    if (icon.limit) w = lo(w, icon.limit);
    h = roundToInt(float(w) * im.h / im.w);
    if (w <= 0 || h <= 0) return r;
    int x = r.x + (r.r - r.x - w) * lo(2, icon.x) / 2;
    int y = r.y + (height - h) * lo(2, icon.y) / 2;
    Item image = item;
    image.box = {x, y, x + w, y + h};
    image.texture = SCALE;
#if WITH_MODULATION
    image.tint = cascadeColor(item.tint, icon.color[item.state]);
    TintScope tint(image.tint);
#endif
    textureRect(image, id);
    if (beside) {
        if (icon.x == 0) r.x += w + icon.gap;
        else r.r -= w + icon.gap;
    }
    return r;
}
