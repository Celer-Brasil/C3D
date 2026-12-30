#include <cmath>
// Included after the generated app and host harness. Real input coordinates,
// same fixed-step loop, renderer, signals and Bullet implementation as APP1.
#include <cassert>
using namespace app;
extern bool forceFullRaster;
int main(int argc, char **argv) {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    forceFullRaster = argc > 1 && !strcmp(argv[1], "full");
    bool inspect = forceFullRaster || (argc > 1 && !strcmp(argv[1], "damage"));
    int index = 0, partial = 0, skipped = 0;
    auto stepHost = [&](int ms, int x = -1, int y = -1) {
        ::stepHost(ms, x, y);
        if (!inspect)
            return;
        assert(0 <= frame.left && frame.left <= frame.right && frame.right <= 1024);
        assert(0 <= frame.top && frame.top <= frame.bottom && frame.bottom <= 600);
        // The display sees only the published rectangle. Compare it with
        // the framebuffer, then compare both against the full redraw run.
        static uint16_t panel[600 * 1024];
        for (int j = frame.top; j < frame.bottom; ++j) {
            int pos = j * 1024 + frame.left;
            memcpy(panel + pos, pixels + pos, 2 * (frame.right - frame.left));
        }
        assert(!memcmp(panel, pixels, sizeof(panel)));
        uint32_t hash = 1;
        for (uint16_t pixel : panel)
            hash = (hash ^ pixel) * 16777619u;
        printf("FRAME %d %08x\n", index++, hash);
        if (worldActive && !forceFullRaster) {
            int area = (frame.right - frame.left) * (frame.bottom - frame.top);
            partial += area > 0 && area < 600 * 1024;
            skipped += !area;
        }
    };
    stepHost(0);
    assert(same(str(nodes[root].v[P_name]), "MainMenu"));
    auto menuTap = [&](int id) {
        auto r = last[id].box;
        assert(last[id].active);
        stepHost(17, (r.x + r.r) / 2, (r.y + r.b) / 2);
        stepHost(17);
    };
    int credits = find(root, "HBoxContainer/MainButtons/Credits");
    int view = find(root, "HBoxContainer/Credits/ScrollContainer");
    int caption = find(view, "Credits");
    bool snapshots = argc > 1 && !strcmp(argv[1], "screens");
    if (snapshots)
        capture("menu.raw");
    assert(!last[view].active);
    menuTap(credits);
    assert(last[view].active && last[caption].active);
    auto bounds = last[view].box;
    auto button = last[credits].box;
    auto start = last[caption].box;
    assert(bounds.x >= button.r && start.b > bounds.b);
    if (snapshots)
        capture("credits.raw");
    stepHost(17, 620, 446);
    stepHost(25, 620, 308);
    stepHost(25, 620, 140);
    stepHost(17);
    if (snapshots)
        capture("scroll.raw");
    assert(nodes[view].v[P_scroll_vertical].num() > 0 && last[caption].box.y < start.y);
    assert(clipped(caption, last[caption].box).y == bounds.y + width(metricsFor(view).pad[1]));
#if WITH_FLOW && WITH_SCROLL
    if (nodes[caption].v[P_autowrap_mode].num()) {
        assert(same(str(nodes[credits].v[P_text]), "Voltar"));
        assert(last[caption].box.r <= clipped(caption, bounds).r + 1);
        auto bar = barRects(view, 1);
        assert(bar.travel > 0 && bar.limit > 0 && bar.grip.y > bar.track.y && bar.grip.r > bar.grip.x);
        if (snapshots)
            printf("CREDITS width=%d lines=%d scroll=%d\n",
                   int(nodes[caption].v[P_size].x), labelLines(caption), bar.limit);
        int x = (bar.grip.x + bar.grip.r) / 2;
        stepHost(17, x, (bar.grip.y + bar.grip.b) / 2);
        stepHost(25, x, bar.track.b);
        stepHost(17);
        assert(nodes[view].v[P_scroll_vertical].num() == bar.limit);
        if (snapshots)
            capture("end.raw");
        stepHost(17, x, bar.track.y + 1);
        stepHost(17);
        assert(nodes[view].v[P_scroll_vertical].num() == bar.limit - views[view].room[1]);
        if (snapshots)
            capture("page.raw");
    }
#endif
    menuTap(credits);
    assert(!last[view].active && !last[caption].active);
    if (snapshots)
        capture("returned.raw");
    int practice = find(root, "HBoxContainer/MainButtons/Practice");
    auto box = last[practice].box;
    assert(practice && box.r > box.x && box.b > box.y);
    stepHost(17, (box.x + box.r) / 2, (box.y + box.b) / 2);
    stepHost(17);
    assert(worldActive && same(str(nodes[root].v[P_name]), "Alley"));
    int ball = find(root, "Ball"), pins = find(root, "Pins2"), ui = find(root, "UI");
    bool card = false;
    for (int item = nodes[ui].first; item; item = nodes[item].next)
        card |= same(str(nodes[item].v[P_name]), "ScoreCard");
    int player = idOf(nodes[ball].v[FIELD_thrower]);
    auto v = nodes[ball].v;
    assert(!error && player && length(nodes[pins].v[FIELD_pins]) == 10);
    bool miss = argc > 1 && !strcmp(argv[1], "miss");
    int ms = miss ? 17 : 134;
    for (int i = 0; i < 7; i++)
        stepHost(ms);
    if (snapshots)
        capture("lane.raw");
#if WITH_LAMPS
    if (argc > 1 && !strcmp(argv[1], "lights")) {
        assert(LAMP_COUNT == 8);
        static uint16_t original[600 * 1024];
        memcpy(original, pixels, sizeof(original));
        auto change = [&](int property, V value, bool restored) {
            int count = 0;
            for (int id = 1; id <= high; ++id)
                if (nodes[id].inside && lampSlots[nodes[id].def]) {
                    write(node(id), property, value);
                    ++count;
                }
            assert(count == 8);
            stepHost(0);
            assert(!error && (!memcmp(original, pixels, sizeof(original))) == restored);
        };
        change(P_shadow_enabled, boolean(false), false);
        change(P_shadow_enabled, boolean(true), true);
        change(P_light_energy, number(0), false);
        change(P_light_energy, number(1), true);
        change(P_visible, boolean(false), false);
        change(P_visible, boolean(true), true);
        world(0);
        puts("APP1 lights restored OK");
        return 0;
    }
#endif
    auto gauge = last[find(ui, "ProgressBar")].box;
    auto gaugePixel = [&](int x) {
        int y = (gauge.y + gauge.b) / 2;
        assert(x >= 0 && x < 1024 && y >= 0 && y < 600);
        return pixels[y * 1024 + x];
    };
    uint16_t empty = gaugePixel(gauge.x + 1);
    const int n = miss ? 1 : 2;
    for (int k = 0; k < n; k++) {
        for (int i = 0; i < (miss ? 1 : 9); i++)
            stepHost(ms, 970, 450);
        assert(v[FIELD_throw_multiplier].real() > 0);
        if (card && !miss && !k) {
            assert(gaugePixel(gauge.x + 1) != empty);
            assert(gaugePixel(gauge.x + 1) != gaugePixel(gauge.r - 2));
        }
        if (snapshots && !k)
            capture("charge.raw");
        stepHost(ms);
        assert(truth(v[FIELD_launched]) && !truth(v[P_freeze]));
        float start = nodes[camera].v[P_position].z;
        float travel = 0;
        for (int i = 0; i < 16000 / ms && truth(v[FIELD_launched]); i++) {
            stepHost(ms);
            float d = start - nodes[camera].v[P_position].z;
            if (d > travel)
                travel = d;
        }
        assert(!truth(v[FIELD_launched]) && truth(v[P_freeze]));
        stepHost(ms);
        int score = nodes[player].v[FIELD_score].num();
        assert(score >= 0 && score <= 10);
        if (miss)
            assert(!score && nodes[player].v[FIELD_throws].num() == 1);
        else {
            assert(score > 0 && travel > 10);
            if (!k)
                assert(length(nodes[pins].v[FIELD_fallen_pins]) == score);
            else {
                assert(!nodes[player].v[FIELD_throws].num());
                assert(nodes[globals[1]].v[FIELD_frames].num() == 1);
                assert(!length(nodes[pins].v[FIELD_fallen_pins]));
            }
        }
        char expected[32];
        snprintf(expected, sizeof expected, card ? "%d pts" : "Score: %d", score);
        assert(same(str(nodes[find(ui, "Score")].v[P_text]), expected));
        if (card) {
            snprintf(expected, sizeof expected, "Rodada %d", 1 + nodes[globals[1]].v[FIELD_frames].num());
            assert(same(str(nodes[find(ui, "FrameLabel")].v[P_text]), expected));
        }
        if (snapshots && !k)
            capture("score.raw");
    }
    // Cross the lane edge and come back. The moving shadow extends outside
    // the ball's projected bounds and has to follow the recessed gutter.
    if (inspect || snapshots) {
        const float initial = v[P_position].x;
        for (int i = 0; i < 5; ++i)
            stepHost(134, 56, 222);
        stepHost(134);
        assert(initial - v[P_position].x > 0.6f);
        if (snapshots)
            capture("gutter.raw");
        for (int i = 0; i < 5; ++i)
            stepHost(134, 56, 378);
        stepHost(134);
        assert(fabsf(initial - v[P_position].x) < 0.02f);
    }
    float x = v[P_position].x;
    stepHost(34, 60, 200);
    assert(v[P_position].x < x);
    stepHost(34, 960, 120);
    assert(v[P_rotation].y > 0);
    assert(!error);
    if (inspect)
        printf("DAMAGE partial=%d unchanged=%d\n", partial, skipped);
    world(0);
    puts("APP1 PinPal OK");
}
