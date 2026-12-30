// The frame and its optional suffix are borrowed for the duration of tick().
// Keep only copied samples. Dispatch releases before reassigning their slots.
static void fingerEvent(int index, bool begin) {
    auto &p = fingers[index];
#if INPUT_HOOK || WITH_TOUCH_BUTTONS
    float x = (p.x - ox) / Z, y = (p.y - oy) / Z;
#endif
#if INPUT_HOOK
    p.handled = screenContact(index, x, y, p.down, p.down && !begin);
#endif
#if WITH_TOUCH_BUTTONS
    // Always cancel the owner's capture, including releases handled by a script.
    if (!p.handled || !p.down)
        touchButtons(index, x, y, p.down, begin);
#endif
}

static void contacts() {
    struct Sample { int track, x, y; };
    Sample samples[5]{};
    int count = screen->touchX >= 0 ? 1 : 0;
    samples[0] = {0, screen->touchX, screen->touchY};
#ifdef CELER_APP_TOUCH_V1
    if (screen->bytes >= sizeof(CelerAppFrameTouches)) {
        auto &ext = *reinterpret_cast<CelerAppFrameTouches *>(screen);
        if (ext.touchAbi == CELER_APP_TOUCH_V1) {
            ext.requestTouches = CELER_APP_TOUCH_V1;
            if (ext.touchCount && ext.touchCount <= 5) {
                count = ext.touchCount;
                for (int i = 0; i < count; ++i) {
                    const auto &p = ext.touches[i];
                    samples[i] = {p.id, p.x, p.y};
                }
            }
        }
    }
#endif
#if !WORLD_ONLY
    // Godot emulates the mouse with one contact. Don't transfer a drag
    // to an already held secondary finger when the first one lifts.
    static int pointer; // slot + 1
#endif
    for (int i = 0; i < 5; ++i) {
        auto &p = fingers[i];
        if (!p.down) continue;
        int j = 0;
        while (j < count && p.track != samples[j].track) ++j;
        if (j < count) continue;
        p.down = false;
        fingerEvent(i, false);
#if !WORLD_ONLY
        if (pointer == i + 1) {
            pointerInput(-1, -1);
            pointer = 0;
        }
#endif
    }
    for (int j = 0; j < count; ++j) {
        auto &s = samples[j];
        int i = 0;
        while (i < 5 && !(fingers[i].down && fingers[i].track == s.track)) ++i;
        bool begin = i == 5;
        if (begin) {
            i = 0;
            while (i < 5 && fingers[i].down) ++i;
            if (i == 5) break;
        }
        auto &p = fingers[i];
        if (!begin && p.x == s.x && p.y == s.y) continue;
        p = {s.track, s.x, s.y, true, false};
        fingerEvent(i, begin);
#if !WORLD_ONLY
        if (begin && !j && !p.handled) pointer = i + 1;
#endif
    }
#if !WORLD_ONLY
    if (pointer) {
        const auto &p = fingers[pointer-1];
        if (!p.handled) pointerInput(p.x, p.y);
    }
#endif
    wasDown = count != 0;
}
