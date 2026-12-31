#include <cassert>
using namespace app;
static void tap(int x, int y, int delay = 80) {
    stepHost(16, x, y);
    stepHost(delay);
}
static void waitFor(int ticks) {
    while (ticks-- > 0)
        stepHost(20);
}
int main(int argc, char **argv) {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
#ifdef ACTION_EDGES
    assert(argc == 2);
    stepHost(17);
#else
    stepHost(0);
#endif
#if defined(PAUSED_AREAS)
    printf("TRACE [");
    auto sample = [&](int option) {
        if (option >= 0)
            invoke(node(app::root), METHOD_change, {integer(option)});
        waitFor(6);
        printf("%s[%d,%d,%d]", option < 0 ? "" : ",", nodes[app::root].v[FIELD_enters].num(),
               nodes[app::root].v[FIELD_exits].num(), invoke(node(app::root), METHOD_status, {}).num());
        assert(!error);
    };
    for (int i = -1; i <= 4; ++i) sample(i);
    puts("]");
#elif defined(FINGER)
    int jump = find(root,"Group/Jump"), shoot = find(root,"Group/Shoot");
    assert(jump && shoot && truth(nodes[root].v[P_visible]));
    printf("TRACE [");
    bool startedTrace = false;
    auto sample = [&]() {
        auto axis = builtin({}, M_get_vector, {text("west"), text("east"), text("north"), text("south")});
        printf("%s[%d,%d,%s,%s,%s,%d,%.2f,%.2f,%d,%d,%d,%d]", startedTrace ? "," : "",
               nodes[root].v[FIELD_presses].num(), nodes[root].v[FIELD_releases].num(),
               nodes[jump].touchHeld ? "true":"false", nodes[shoot].touchHeld ? "true":"false",
               strength("jump") ? "true":"false", int(strength("shoot")), strength("east"), axis.x,
               nodes[root].v[FIELD_jumps].num(), nodes[root].v[FIELD_stops].num(),
               nodes[root].v[FIELD_actions].num(), nodes[root].v[FIELD_propagated].num());
        startedTrace = true;
    };
    auto touch = [&](int x=-1, int y=-1) { stepHost(17,x,y); sample(); };
    sample();
    assert(pixel(pixels[80*SX+110]) == 0xffff && pixel(pixels[80*SX+470]) == 0xf800);
    assert(pixel(pixels[60*SX+70]) == 0x001f);
    touch(52,42); touch();
    touch(110,80);
    assert(pixel(pixels[80*SX+110]) == 0x07e0);
    touch(110,80); touch(260,80); touch(190,80); touch(260,80); touch();
    assert(pixel(pixels[80*SX+110]) == 0xffff);
    touch(110,80);
    write(node(nodes[jump].parent), P_visible, boolean(false));
    sample();
    write(node(nodes[jump].parent), P_visible, boolean(true));
    touch(); touch(205,80); touch(110,80); touch(); touch(470,80); touch();
    touch(110,80);
    V group = node(nodes[jump].parent);
    builtin(group, M_remove_child, {node(jump)});
    assert(!nodes[jump].touchHeld && !strength("jump"));
    builtin(group, M_add_child, {node(jump)});
    sample(); touch();
    touch(600,320); touch(630,320); touch();
    puts("]");
#elif defined(MOOD) || defined(GRID) || defined(NAMES) || defined(BOXES) || defined(BUTTONS) || defined(FLOW) || defined(ACTION_EDGES)
#ifdef MOOD
    auto sample = []() { invoke(node(root), METHOD_sample, {}); };
    sample();
    capture("panel.raw");
    for (auto key : {"%Night", "%Night", "%SDFGI", "%Sunrise", "%SDFGI"}) {
        int id = find(root, key);
        assert(id);
        Rect r = last[id].box;
        assert(r.r > r.x && r.b > r.y);
        tap((r.x + r.r) / 2, (r.y + r.b) / 2);
        sample();
        if (truth(nodes[find(root, "%SDFGI")].v[P_button_pressed]))
            capture("selected.raw");
    }
    write(node(find(root, "%Day")), P_button_pressed, boolean(true));
    sample();
#elif defined(BUTTONS)
    int key = find(root, "Key");
    V control = node(key);
    auto sample = []() { invoke(node(root), METHOD_sample, {}); };
    for (int mode = 0; mode < 8; mode++) {
        if (mode == 1)
            write(control, P_action_mode, integer(0));
        if (mode == 2) {
            write(control, P_action_mode, integer(1));
            write(control, P_toggle_mode, boolean(true));
        }
        if (mode == 4)
            write(control, P_disabled, boolean(true));
        if (mode == 5) {
            write(control, P_disabled, boolean(false));
            write(control, P_button_pressed, boolean(true), false);
        }
        append(nodes[root].v[FIELD_trace], cast(integer(mode), STR));
        stepHost(17, 12, 12);
        sample();
        if (mode == 0)
            assert(pixel(pixels[SX * 12 + 12]) == 0x07e0);
        if (mode == 4)
            assert(pixel(pixels[SX * 12 + 12]) == 0xf800);
        if (mode == 6) {
            write(control, P_disabled, boolean(true));
            sample();
        }
        if (mode == 7) {
            stepHost(17, 56, 56);
            sample();
        }
        stepHost(17);
        sample();
        if (mode == 6)
            write(control, P_disabled, boolean(false));
    }
#elif defined(ACTION_EDGES)
    // Match Godot's first single tick, then either 2 or alternating 0/1.
    for (int i = 1; i < 20; ++i)
        stepHost(atoi(argv[1]) == 30 ? 34 : (i % 2 ? 8 : 9));
#else
    capture("before.raw");
    for (int i = 0; i < 120 && !truth(nodes[root].v[FIELD_done]); ++i) {
        stepHost(17);
        if (i == 1)
            capture("reflow.raw");
    }
    capture("after.raw");
    assert(truth(nodes[root].v[FIELD_done]));
#endif
    auto trace = nodes[root].v[FIELD_trace];
    printf("TRACE [");
    for (int i = 0; i < length(trace); ++i) {
        V v = at(trace, i);
        if (i)
            printf(",");
        if (v.t == BOOL)
            printf("%s", truth(v) ? "true" : "false");
        else if (v.t == STR)
            printf("\"%s\"", str(v));
        else {
            assert(v.t == INT || v.t == REAL);
            printf("%.9g", v.real());
        }
    }
    printf("]\n");
#ifdef NAMES
    // Removing Left clears the outer ownership, but children of the
    // detached PackedScene retain their local owner and unique names.
    int left = find(root, "Left"), right = find(root, "Right");
    int score = find(left, "%Score");
    assert(!nodes[left].owner && nodes[score].owner == left);
    auto indexed = [](int id) { return uniqueNodes[id / 32] & (1u << (id % 32)); };
    assert(!indexed(left) && indexed(score));
    // Right's own Score was queued during _ready and removed by flush().
    assert(find(right, "%Score") == find(root, "Score"));
    int type = nodes[left].def;
    destroy(left);
    assert(!indexed(score));
    assert(create(type, 0, root) == left);
    assert(create(type, 0, root) == score);
    assert(!indexed(score) && find(root, "%Score") == find(root, "Score"));
#endif
#ifdef FLOW
    int view = find(root, "View"), body = find(view, "Body");
    const auto &face = faces[widgets[widgetIndex[nodes[body].def]].face];
    const char *word = "áéíóú";
    auto whole = breakLine(word, face, false, 2, 192, 1);
    auto split = breakLine(word, face, false, 3, 192, 1);
    assert(!whole.next && whole.end == word + 10);
    assert(split.end == word + 2 && split.next == split.end);
    // Scroll past the bounded cache, including the last row and a blank
    // line. A shorter replacement must clear the old thumb and offset.
    char buffer[720]{};
    for (int i = 0; i < 160; ++i)
        memcpy(buffer + 4 * i, "abc\n", 4);
    write(node(body), P_text, text(buffer));
    stepHost(17);
    assert(labelLines(body) == 161 && views[view].shown[1]);
    write(node(view), P_scroll_vertical, integer(99999));
    stepHost(17);
    auto bar = barRects(view, 1);
    assert(bar.grip.b == bar.track.b && bar.limit > 4000);
    write(node(body), P_text, text("Fim"));
    stepHost(17);
    assert(!views[view].shown[1] && !nodes[view].v[P_scroll_vertical].num() && labelLines(body) == 1);
#endif
#elif defined(GAUGE)
    int boost = find(root, "Boost"), energy = find(root, "Energy");
    assert(boost && energy && last[energy].progress == 1);
    capture("normal.raw");
    tap(830, 52);
    assert(last[energy].progress == 0 && last[energy].value == .25f);
    assert(last[boost].box.r - last[boost].box.x == 440);
    assert(nodes[boost].v[P_value].num() == 80);
    capture("adjusted.raw");
    write(node(boost), P_ratio, number(1.5f));
    stepHost(17);
    assert(last[boost].value == 1.f);
#elif defined(NINE_PATCH)
    int a = find(root, "A"), c = find(root, "C"), e = find(root, "E");
    int f = find(root, "F"), g = find(root, "G"), i = find(root, "I");
    assert(a && c && e && f && g && i);
    int fabric = last[i].image;
    assert(minimumSize(c).x == 64 && minimumSize(c).y == 64);
    capture("normal.raw");
    tap(830, 52);
    assert(!truth(nodes[a].v[P_draw_center]) && truth(nodes[e].v[P_draw_center]));
    assert(nodes[c].v[P_patch_margin_left].num() == 24 && nodes[c].v[P_patch_margin_right].num() == 40);
    assert(at(nodes[g].v[P_region_rect], 0).x == 96);
    assert(last[i].image != fabric && last[i].image >= 0);
    int swatch = nodes[root].last;
    assert(def(swatch).kind == K_NinePatchRect && last[swatch].box.b == 84);
    assert(at(nodes[swatch].v[P_region_rect], 0).x == 96 && at(nodes[a].v[P_region_rect], 0).x == 0);
    capture("adjusted.raw");
    // Redraw only the middle of a tiled image, crossing the open center.
    static uint16_t saved[SX * SY];
    memcpy(saved, pixels, sizeof pixels);
    dirty = {78, 119, 294, 230};
    paint(a);
    dirty = {750, 278, 910, 384};
    paint(f);
    assert(!memcmp(saved, pixels, sizeof pixels));
    // These changes affect a single widget, without resizing its box.
    write(node(e), P_draw_center, boolean(false));
    stepHost(17);
    assert(pixel(pixels[330 * SX + 510]) == BACKGROUND);
    write(node(c), P_patch_margin_top, integer(8));
    assert(minimumSize(c).y == 40);
    write(node(i), P_texture, {});
    stepHost(17);
    assert(last[i].image < 0 && pixel(pixels[472 * SX + 810]) == BACKGROUND);
#elif defined(ALPHA)
    int lights = find(root, "Lights"), berry = find(root, "Lights/Berry");
    assert(lights && berry && last[berry].active);
    assert((last[berry].tint >> 24) == 184);
    static uint16_t initial[SX * SY];
    memcpy(initial, pixels, sizeof pixels);
    capture("normal.raw");
    tap(710, 414);
    assert((last[berry].tint >> 24) == 179);
    assert(memcmp(initial, pixels, sizeof pixels));
    capture("cool.raw");
    tap(710, 414);
    assert(!memcmp(initial, pixels, sizeof pixels));
    write(node(lights), P_self_modulate, rgba(0, 0, 0, 0));
    stepHost(17);
    assert(!memcmp(initial, pixels, sizeof pixels)); // self_modulate never affects children
    int player = find(root, "AnimationPlayer"), pins = find(root, "Pins");
    animate(player, "fade", 0.5f);
    V color = nodes[pins].v[P_self_modulate];
    assert(color.t == COLOR && uint32_t(color.i) == 0x80ffc080u);
    animate(player, "fade", 1.f);
    assert(uint32_t(nodes[pins].v[P_self_modulate].i) == 0x00ff8000u);
#elif defined(TEXTURE_RECT)
    int picture = find(root, "Scale/Picture");
    assert(picture && last[picture].active);
    capture("normal.raw");
    tap(876, 561);
    assert(nodes[picture].v[P_stretch_mode].num() == 6);
    assert(truth(nodes[find(root, "Tile/Picture")].v[P_flip_h]));
    assert(truth(nodes[find(root, "Keep/Picture")].v[P_flip_v]));
    capture("adjusted.raw");
    int clip = find(root, "Clip/Picture");
    // KEEP_CENTERED can extend past a small Control. Hide the image
    // without changing the parent and check for stale pixels.
    write(node(clip), P_stretch_mode, integer(3));
    stepHost(17);
    assert(pixels[414 * SX + 884] != pixels[414 * SX + 780]);
    write(node(clip), P_visible, boolean(false));
    stepHost(17);
    assert(pixels[414 * SX + 884] == pixels[414 * SX + 780]);
    for (int mode = 0; mode < 6; ++mode) {
        write(node(picture), P_expand_mode, integer(mode));
        V m = minimumSize(picture);
        const int widths[] = {144, 0, 224, 336, 0, 0};
        const int heights[] = {96, 0, 0, 0, 232, 155};
        assert(m.x == widths[mode] && m.y == heights[mode]);
    }
#elif defined(ROTATED)
    int title = find(root, "Title");
    assert(title && last[title].active);
    auto pose = last[title].pose;
    assert(pose.x == 793 && pose.y == 180);
    static uint16_t initial[1024 * 600];
    memcpy(initial, pixels, sizeof pixels);
    for (float angle : {-1.5707963f, 3.1415926f, 0.f, .25f}) {
        write(node(title), P_rotation, number(angle));
        stepHost(17);
        assert(frame.right > frame.left);
        assert((memcmp(initial, pixels, sizeof pixels) == 0) == (angle == .25f));
    }
    write(node(title), P_visible, boolean(false));
    stepHost(17);
    assert(memcmp(initial, pixels, sizeof pixels));
    write(node(title), P_visible, boolean(true));
    stepHost(17);
    assert(!memcmp(initial, pixels, sizeof pixels));
#elif defined(DEFAULT_UI)
    // Tema padrão do Godot sem Theme no projeto. O CheckBox alterna pelo toque e
    // o CheckButton e o slider mudam pelo script, como na referência do Godot.
    int frame = find(root, "Frame"), sound = find(root, "Frame/Menu/Sound");
    int vibration = find(root, "Frame/Menu/Vibration"), volume = find(root, "Frame/Menu/Volume");
    int start = find(root, "Frame/Menu/Start"), exit_ = find(root, "Frame/Menu/Exit");
    assert(frame && sound && vibration && volume && start && exit_);
    capture("normal.raw");
    auto rgb = [](int x, int y) { return pixel(pixels[y * SX + x]); };
    // Painel 60% sobre o fundo e botão 60% sobre o painel. Com a mistura
    // arredondada o botão fica cinza 32 como no Godot (34), não (24, 32, 24).
    assert(rgb(8, 8) == BACKGROUND && BACKGROUND == 0x4a69);
    // Abaixo do separador há só o painel sobre o fundo.
    assert(rgb(last[frame].box.x + 500, last[frame].box.b - 100) == 0x2965);
    assert(rgb(last[start].box.x + 8, (last[start].box.y + last[start].box.b) / 2) == 0x2104);
    assert(rgb(last[exit_].box.x + 8, (last[exit_].box.y + last[exit_].box.b) / 2) == 0x2124);  // 30% sobre o painel
    tap((last[sound].box.x + last[sound].box.r) / 2, (last[sound].box.y + last[sound].box.b) / 2);
    assert(truth(nodes[sound].v[P_button_pressed]));
    write(node(vibration), P_button_pressed, boolean(true));
    write(node(volume), P_value, number(25));
    stepHost(17);
    capture("toggled.raw");
#elif defined(THEME)
    auto rgb = [](int x, int y) { return pixel(pixels[y * SX + x]); };
    int route = find(root, "Route"), sail = find(root, "Sail"), info = find(root, "Info");
    assert(route && sail && info);
    capture("normal.raw");
    int background = rgb(710, 520);
    // Only the disabled button casts a box shadow. Its paint extends past its
    // hit box, including on frames where the style changes or vanishes.
    assert(rgb(710, 501) < rgb(710, 507) && rgb(710, 507) < background);
    assert(rgb(710, 513) == background && rgb(606, 465) < background);
    assert(rgb(36, 36) == rgb(0, 0) && rgb(36, 250) != rgb(40, 250));
    assert(rgb(635, 389) == 0xfdee && rgb(635, 465) == 0x19a8);
    assert(rgb(612, 358) == rgb(600, 358));
    // The top arc is smooth in the normal style and explicitly aliased
    // when pressed. The opposite corners must use the same coverage.
    auto smooth = [&](int body) {
        int mixed = 0;
        for (int i = 0; i < 14; ++i) {
            int color = rgb(612 + i, 358);
            assert(color == rgb(935 - i, 419));
            mixed += color != body && color != rgb(600, 358);
        }
        return mixed;
    };
    assert(smooth(0xfdee) >= 3);
    auto &face = faces[widgets[widgetIndex[nodes[info].def]].face];
    assert(textWidth("iii", face, false) < textWidth("WWW", face, false));
    const char *accent = "é";
    assert(nextGlyph(accent, face, false).code == 233);
    int stage = find(root, "Stage");
    assert(stage && defs[nodes[stage].def].upper);
    int title = find(root, "Title");
    assert(title);
    // Inheritance, per-node overrides and LabelSettings, in the same tree.
    const auto &body = widgets[widgetIndex[nodes[info].def]];
    const auto &tag = widgets[widgetIndex[nodes[stage].def]];
    const auto &heading = widgets[widgetIndex[nodes[title].def]];
    assert((body.shadow >> 16) && body.dx == -2 && body.dy == 3);
    assert(tag.shadow == body.shadow && tag.dx == 1 && tag.dy == 2);
    assert(heading.shadow != body.shadow && heading.dx == 1 && heading.dy == 3);
    const auto area = paintedBounds(last[info]);
    assert(area.x == last[info].box.x - 2 && area.b == last[info].box.b + 3);
    assert(lineOffset(info, 1, face) == lineMetrics[nodes[info].def].height + 3);
    const char *lower = "ção", *upper = "ÇÃO";
    while (*lower)
        assert(&nextGlyph(lower, face, true) == &nextGlyph(upper, face, false));
    assert(!*upper && textWidth("Navegação", face, true) == textWidth("NAVEGAÇÃO", face, false));
    tap(635, 465);
    assert(truth(nodes[sail].v[P_visible]));
    stepHost(17, 635, 389);
    capture("down.raw");
    assert(rgb(635, 389) == 0x7f19);
    // The accent grows out of the Control without changing its hit area.
    // The selected style explicitly disables antialiasing.
    for (int x = 605; x < 619; ++x)
        assert(rgb(x, 355) == background || rgb(x, 355) == 0x7f19);
    assert(rgb(604, 389) == background && rgb(605, 389) == 0x7f19);
    assert(rgb(940, 389) == 0x7f19 && rgb(941, 389) == background);
    assert(rgb(780, 354) == background && rgb(780, 355) == 0x7f19);
    assert(rgb(780, 421) == 0x7f19 && rgb(780, 422) == background);
    stepHost(17);
    capture("active.raw");
    assert(rgb(710, 501) == background && rgb(606, 465) == background);
    assert(rgb(635, 389) == 0x7f19 && rgb(635, 465) == 0xfdee);
    assert(same(str(nodes[info].v[P_text]), "Rumo a nordeste\n12 milhas até o farol"));
    tap(608, 389);
    assert(rgb(605, 389) == 0x7f19);
    tap(635, 389);
    assert(rgb(605, 389) == background && rgb(940, 389) == background);
    assert(rgb(635, 389) == 0xfdee && rgb(635, 465) == 0x19a8);
    tap(635, 389);
    tap(635, 465);
    capture("departed.raw");
    assert(rgb(710, 501) == background);
    assert(!truth(nodes[sail].v[P_visible]) && !truth(nodes[route].v[P_visible]));
    int distance = find(root, "Distance");
    assert(distance && last[distance].active);
    V bar = node(distance);
    assert(read(bar, P_value).num() == 30 && read(bar, P_ratio).real() == .25f);
    write(bar, P_show_percentage, boolean(false));
    stepHost(17);
    int fill = rgb(635, 389), track = rgb(900, 389);
    assert(fill == 0x0b4c && track == 0x08c4);
    assert(rgb(692, 389) == fill && rgb(693, 389) == track);
    assert(rgb(774, 389) == track);
    assert(rgb(941, 389) == track && rgb(942, 389) == background);
    for (int mode = 1; mode < 4; ++mode) {
        write(bar, P_fill_mode, integer(mode));
        stepHost(17);
        assert(rgb(635, 389) == track);
        assert(rgb(900, 389) == (mode == 1 ? fill : track));
        assert(rgb(774, 375) == (mode == 2 ? fill : track));
        assert(rgb(774, 402) == (mode == 3 ? fill : track));
    }
    write(bar, P_value, number(32.7f));
    assert(read(bar, P_value).num() == 32);
    write(bar, P_value, integer(-1));
    stepHost(17);
    assert(read(bar, P_value).num() == 10 && rgb(774, 402) == track);
    write(bar, P_value, integer(123));
    stepHost(17);
    assert(read(bar, P_value).num() == 90 && rgb(774, 375) == fill);
    // Compare the packed RGB565 path against independent channel arithmetic
    // on a clipped, odd-length row, including the opaque and transparent ends.
    // The blend rounds to nearest: truncating darkens translucent themes.
    dirty = {1, 0, 1022, 1};
    for (unsigned alpha = 0; alpha <= 32; ++alpha) {
        for (int i = 0; i < SX; ++i)
            pixels[i] = pixel(i * 17431);
        unsigned ink = (0xd4a7 + alpha * 937) & 65535;
        span(-8, SX + 7, 0, (alpha << 16) | ink);
        for (int i = 0; i < SX; ++i) {
            unsigned base = (i * 17431) & 65535;
            unsigned weight = i >= dirty.x && i < dirty.r ? alpha : 0;
            auto channel = [&](unsigned shift, unsigned mask) {
                unsigned a = (base >> shift) & mask, b = (ink >> shift) & mask;
                return ((a * (32 - weight) + b * weight + 16) / 32) << shift;
            };
            unsigned expected = channel(0, 31) | channel(5, 63) | channel(11, 31);
            assert(pixel(pixels[i]) == expected);
            uint16_t single = pixel(base);
            blend(single, ink, weight);
            assert(pixel(single) == expected);
        }
    }
#elif defined(MINES)
    tap(122, 546);
    auto grid = nodes[root].v[FIELD_grid];
    printf("grid=%d\n", length(grid));
    assert(length(grid) == 288);
    tap(332, 96);
    int opened = 0, mines = 0, bomb = 0;
    for (int i = 0; i < 288; i++) {
        auto &tile = nodes[idOf(at(grid, i))];
        if (tile.v[FIELD_state].i == 2) {
            mines++;
            bomb = i;
        }
        if (!tile.v[FIELD_is_hidden].i)
            opened++;
    }
    printf("open=%d mines=%d\n", opened, mines);
    assert(opened == 109 && mines == 40);

    auto pos = nodes[idOf(at(grid, bomb))].v[P_position];
    tap(44 + int(pos.x * .75f), 12 + int(pos.y * .75f), 510);
    assert(nodes[idOf(at(grid, bomb))].v[FIELD_is_flagged].i);
    tap(44 + int(pos.x * .75f), 12 + int(pos.y * .75f), 510);
    tap(44 + int(pos.x * .75f), 12 + int(pos.y * .75f));
    assert(!nodes[root].v[FIELD_can_click].i);

    for (int i = 0; i < 3; i++) {
        tap(122, 546);
        tap(332, 96);
    }
    tap(900, 366);
    tap(900, 426);
    tap(840, 486);
    tap(905, 543);
    waitFor(80);
#elif defined(SNAKE)
    tap(630, 484);
    waitFor(120);
    int grid = find(app::root, "%Grid"), timer = find(grid, "Timer"), snake = find(grid, "Snake");
    printf("snake=%d grid=%d timer=%d\n", snake, grid, timer);
    assert(nodes[grid].v[P_visible].i && nodes[snake].first);
    auto head = [&] { return nodes[nodes[snake].first].v[FIELD_cell]; };
    auto before = head();
    waitFor(12);
    assert(!equal(before, head()));
    app::V dir = nodes[snake].v[FIELD__direction];
    tap(642, 552);
    waitFor(12);
    assert(!equal(dir, nodes[snake].v[FIELD__direction]));
    tap(292, 552);
    waitFor(20);
    assert(nodes[timer].v[P_paused].i);
    before = head();
    waitFor(25);
    assert(equal(before, head()));
    tap(292, 552);
    waitFor(25);
    assert(!nodes[timer].v[P_paused].i && !equal(before, head()));
    // The game decides how to move, grow, score, save, and change scenes.
    auto food = node(find(grid, "Food"));
    int points = find(app::root, "%Points");
    auto width = nodes[grid].v[FIELD_grid_width], height = nodes[grid].v[FIELD_grid_height];
    for (int i = 1; i <= 5; i++) {
        write(food, FIELD_cell, invoke(node(snake), METHOD_get_next_step, {width, height}));
        invoke(node(grid), METHOD_step, {});
        assert(nodes[points].v[FIELD_count].i == 5 * i);
        stepHost(0);
    }
    assert(nodes[timer].v[P_wait_time].real() < .19f);
    write(food, FIELD_cell, vec((int(head().x) + 3) % width.i, (int(head().y) + 3) % height.i, IVEC));
    for (int i = 0; i < 3; i++) {
        invoke(node(grid), METHOD_snake_turn_left, {});
        invoke(node(grid), METHOD_step, {});
        stepHost(0);
    }
    assert(!nodes[timer].v[P_time_left].real());
    assert(frame.save && strstr(frame.storage, "25"));
    waitFor(102);
    assert(same(str(nodes[app::root].v[P_name]), "GameOver"));
    waitFor(201);
    assert(same(str(nodes[app::root].v[P_name]), "Title"));
#else
    int ball = find(app::root, "Ball");
    int paddle = find(app::root, "Left");
    assert(nodes[ball].v[FIELD_direction].x < 0);
    auto y = nodes[paddle].v[P_position].y;
    stepHost(80, 45, 230);
    assert(nodes[paddle].v[P_position].y < y);
    stepHost(16);
    waitFor(150);
    printf("x:%f dir:%f\n", nodes[ball].v[P_position].x, nodes[ball].v[FIELD_direction].x);
    assert(nodes[ball].v[FIELD_direction].x > 0);
    waitFor(700);
#endif
    return error;
}
