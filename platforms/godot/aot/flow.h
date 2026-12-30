// A view into the original UTF-8 string. Measuring and drawing use exactly
// the same breaks, without allocating a string per line on the device.
struct TextLine {
    const char *start, *end, *next;
    int pixels;
};
bool lineSpace(char c) {
    return c == ' ' || c == '\t' || c == '\r';
}
TextLine breakLine(const char *s, const Face &f, bool upper, int mode, int trim, int room) {
    if (mode && (trim & 64))
        while (lineSpace(*s))
            ++s;
    const char *start = s, *word = nullptr;
    int used = 0, beforeWord = 0;
    while (*s && *s != '\n') {
        const char *p = s;
        const auto &glyph = nextGlyph(s, f, upper);
        if (!lineSpace(*p)) {
            if (p != start && (lineSpace(p[-1]) || p[-1] == '-')) {
                word = p;
                beforeWord = used;
            }
            if (mode && p != start && used + glyph.advance - trailingGap(f, s) > room * 16) {
                // WORD keeps an overlong word whole. SMART falls back to
                // a glyph boundary, even if only one glyph fits.
                if (mode != 1 && word) {
                    s = word;
                    used = beforeWord;
                    break;
                }
                if (mode != 2) {
                    s = p;
                    break;
                }
            }
        }
        used += glyph.advance;
    }
    const char *end = s;
    if (mode && (trim & 128)) {
        while (end > start && lineSpace(end[-1])) {
            --end;
            const char *p = end;
            used -= nextGlyph(p, f, upper).advance;
        }
    }
    if (end != start)
        used -= trailingGap(f, end);
    return {start, end, *s == '\n' ? s + 1 : (*s ? s : nullptr), (used + 8) / 16};
}
// The most recently measured paragraph is usually the scrolling one.
// Keep a bounded prefix. Longer documents continue with the same iterator.
struct Paragraph {
    int owner, gen, caption, width, mode, count;
    static constexpr int capacity = 128;
    TextLine rows[capacity];
};
Paragraph paragraph;
int labelLines(int id) {
    auto &n = nodes[id];
    int face = widgets[widgetIndex[n.def]].face, mode = n.v[P_autowrap_mode].num();
    auto *text = str(n.v[P_text]);
    if (!face)
        return lines(text);
    const int room = width(n.v[P_size].x);
    auto &p = paragraph;
    if (p.owner == id && p.gen == n.gen && p.caption == n.v[P_text].i && p.mode == mode && p.width == room)
        return p.count;
    p.owner = id;
    p.gen = n.gen;
    p.mode = mode;
    p.width = room;
    p.caption = n.v[P_text].i;
    p.count = 0;
    while (text) {
        auto row = breakLine(text, faces[face], def(id).upper, mode, lineMetrics[n.def].trim, room);
        if (p.count < Paragraph::capacity)
            p.rows[p.count] = row;
        ++p.count;
        text = row.next;
    }
    return p.count;
}
int flowHeight(int id, int count) {
    auto &m = lineMetrics[nodes[id].def];
    return m.height + (count - 1) * hi(1, m.height + m.gap);
}
