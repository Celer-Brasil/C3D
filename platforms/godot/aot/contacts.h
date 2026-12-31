// The frame and its optional suffix are borrowed for the duration of tick().
// Keep only copied samples. Dispatch releases before reassigning their slots.
static void fingerEvent(int index, bool begin) {
    auto &p = fingers[index];
#if INPUT_HOOK || UNHANDLED_HOOK || WITH_TOUCH_BUTTONS
    float x = (p.x - ox) / Z, y = (p.y - oy) / Z;
#endif
#if INPUT_HOOK || UNHANDLED_HOOK
    V event = {p.down && !begin ? SCREEN_DRAG : SCREEN_TOUCH, index * 2 + int(p.down), x, y};
    p.handled = dispatchInput(event, INPUT_HOOK);
    if (!p.handled) p.handled = dispatchInput(event, UNHANDLED_HOOK);
#elif WITH_TOUCH_BUTTONS
    for (int k = touchCount; k-- > 0;)
        touchButton(touchIds[k], index, x, y, p.down, begin);
#endif
}

static void contacts() {
#if WITH_TOUCH_BUTTONS
    for (int k = 0; k < touchCount; ++k) {
        int id = touchIds[k];
        if (nodes[id].touchHeld && !canProcess(id)) cancelTouch(id);
    }
#endif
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
#if WITH_MOUSE_MOTION
        float dx = (s.x - p.x) / Z, dy = (s.y - p.y) / Z;
#endif
        p = {s.track, s.x, s.y, true, false};
        fingerEvent(i, begin);
#if WITH_MOUSE_MOTION
        if (!begin && !i && !p.handled) {
            V motion = {MOUSE_MOTION, 0, dx, dy};
            p.handled = dispatchInput(motion, INPUT_HOOK) || dispatchInput(motion, UNHANDLED_HOOK);
        }
#endif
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
#if WITH_VIRTUAL_STICK
    virtualTap = false;
    bool stickSeen = false;
    for (int i = 0; i < 5; ++i) {
        const auto &p = fingers[i];
        if (!p.down || p.handled) continue;
        if (stickDown && p.track == stickTrack) {
            stickSeen = true;
            float dx = float(p.x - stickOriginX) * (1.f / 48.f);
            float dy = float(p.y - stickOriginY) * (1.f / 48.f);
            float r2 = dx * dx + dy * dy;
            if (r2 > 0.21f) stickDragged = true;
            if (r2 < 0.025f) {
                stickX = stickY = 0.f;
            } else if (r2 > 1.f) {
                float inv = 1.f / vectorRoot(r2);
                stickX = dx * inv;
                stickY = dy * inv;
            } else {
                stickX = dx;
                stickY = dy;
            }
        }
    }
    if (stickDown && !stickSeen) {
        if (!stickDragged && screen->nowMs - stickDownMs < 300u)
            virtualTap = true;
        stickDown = false;
        stickX = stickY = 0.f;
    }
    static int auxTrack = -1;
    bool auxSeen = false;
    for (int i = 0; i < 5; ++i) {
        const auto &p = fingers[i];
        if (!p.down || p.handled) continue;
        if (!stickDown) {
            stickDown = true;
            stickTrack = p.track;
            stickOriginX = p.x;
            stickOriginY = p.y;
            stickDownMs = screen->nowMs;
            stickDragged = false;
            stickX = stickY = 0.f;
        } else if (p.track != stickTrack) {
            auxSeen = true;
            if (auxTrack != p.track) {
                auxTrack = p.track;
                virtualTap = true;
            }
        }
    }
    if (!auxSeen) auxTrack = -1;
#if WITH_ACTION_EDGES
    if (STICK_TAP[0]) {
        int slot = actionSlot(STICK_TAP);
        if (actionMap[slot].name) updateAction(slot);
    }
#endif
#endif
    wasDown = count != 0;
}
