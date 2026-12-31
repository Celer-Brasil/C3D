#include <cassert>
using namespace app;

static void counters(bool report) {
    bool first = true;
    for (const char *path : {"Game", "Menu/Inherited", "Menu/Running", "Off", "Off/Overlay"}) {
        int id = find(root, path);
        assert(id && !error);
        auto &v = nodes[id].v;
        if (report)
            printf("%s[%d,%d,%d,%d,%d]", first ? "" : ",", v[FIELD_idle_count].num() > 0,
                   v[FIELD_physics_count].num() > 0, v[FIELD_inputs].num() > 0,
                   v[FIELD_unhandled].num() > 0, v[FIELD_weight].real() >= .99f);
        first = false;
        for (int key : {FIELD_idle_count, FIELD_physics_count, FIELD_inputs, FIELD_unhandled})
            v[key] = integer(0);
    }
}

static void snapshot(const char *label) {
    auto &v = nodes[root].v;
    printf("PAUSE %s [%d,%d,%d,%d,%d,%d,[", label, invoke(node(root), METHOD_status, {}).num(),
           v[FIELD_timeouts].num(), v[FIELD_game_clock].num(), v[FIELD_menu_clock].num(),
           v[FIELD_progress].real() >= .99f, v[FIELD_blocked].real() >= .99f);
    counters(true);
    puts("]]");
}

static void advance() {
    stepHost(17, 500, 480);
    for (int i=1; i<18; ++i) stepHost(17);
}

int main() {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int ball = find(root, "Rig/Ball");
    assert(worldActive && ball && !error);
    counters(false);
    invoke(node(root), METHOD__pause, {});
    float height = nodes[ball].v[P_position].y;
    advance();
    assert(nodes[ball].v[P_position].y == height);
    snapshot("paused");
    invoke(node(root), METHOD__resume, {});
    advance();
    assert(nodes[ball].v[P_position].y < height - .1f);
    snapshot("running");
    invoke(node(root), METHOD_switch_modes, {});
    advance();
    snapshot("switched");

    for (int option=0; option<3; ++option) {
        auto heightNow = [&]() { return nodes[ball].v[P_position].y; };
        int probe = find(root,"Probe");
        invoke(node(root), METHOD_disable_ball, {integer(option)});
        float y = heightNow();
        for (int i=0; i<12; ++i) stepHost(17);
        bool fell = heightNow() < y - .1f;
        bool hit = hits[probe];
        float stopped = heightNow();
        invoke(node(root), METHOD_enable_ball, {});
        for (int i=0; i<5; ++i) stepHost(17);
        printf("PAUSE body%d [%d,%d,%d,%d]\n", option, fell, hit, hits[probe], heightNow() < stopped);
    }
    // A paused game button cannot re-enter the callback. Resume remains active.
    auto tap = [](int x) { stepHost(17, ox + width(x), oy + width(50)); stepHost(17); };
    tap(450);
    assert(!treePaused && nodes[root].v[FIELD_resumes].num() == 1);
    tap(100);
    assert(treePaused);
    tap(100);
    assert(nodes[root].v[FIELD_pauses].num() == 2);
    tap(450);
    assert(!treePaused && nodes[root].v[FIELD_resumes].num() == 2 && !error);
}
