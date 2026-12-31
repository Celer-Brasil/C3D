// Each TouchScreenButton captures one finger independently. An unrelated
// drag or release must never cancel another finger's action.
// Only the registered buttons participate in per-physics-step input queries.
static uint16_t touchIds[MAX_NODES], touchCount;

static void cancelTouch(int id) {
    Node &n = nodes[id];
    if (!n.touchHeld) return;
    n.touchHeld = false;
#if WITH_ACTION_EDGES
    updateAction(actionSlot(str(n.v[P_action])));
#endif
}

static void forgetTouch(int id) {
    cancelTouch(id);
    for (int i = 0; i < touchCount; ++i) {
        if (touchIds[i] != id) continue;
        --touchCount;
        for (; i < touchCount; ++i) touchIds[i] = touchIds[i+1];
        return;
    }
}

static bool touchStrength(const char *action) {
    if (!*action) return false;
    for (int i = 0; i < touchCount; ++i) {
        const Node &n = nodes[touchIds[i]];
        if (n.touchHeld && same(str(n.v[P_action]), action))
            return true;
    }
    return false;
}

static void setTouchHeld(int id, uint8_t held) {
    auto &n = nodes[id];
    if (n.touchHeld == held) return;
    n.touchHeld = held;
#if WITH_ACTION_EDGES
    updateAction(actionSlot(str(n.v[P_action])));
#endif
    changed = true;
#if INPUT_HOOK || UNHANDLED_HOOK
    sendActionEvent(n.v[P_action], held != 0);
#endif
    emit(id, held ? S_pressed : S_released, {});
}

static void releaseTouchBranch(int id) {
    if (nodes[id].touchHeld) setTouchHeld(id, false);
    for (int ch = nodes[id].first; ch; ch = nodes[ch].next)
        releaseTouchBranch(ch);
}

static void touchButton(int id, int index, float x, float y, bool down, bool begin) {
    auto &n = nodes[id];
    if (!canProcess(id) || n.queued || (n.touchHeld && n.touchHeld != index + 1)) return;
    bool pass = truth(n.v[P_passby_press]);
    if (down && !begin && !pass) return;
    if (!down) {
        setTouchHeld(id, false);
        return;
    }
    // Exported pads sit above scene buttons. A boost or camera tap
    // must not also steer through a transparent touch region below it.
    for (const auto &pad : pads) {
        if (onPad(fingers[index], pad)) {
            setTouchHeld(id, false);
            return;
        }
    }
    const auto &area = touchAreas[touchIndex[n.def]];
    float u = x-area.x, v = y-area.y;
    bool visible = true;
    for (int i = id; i; i = nodes[i].parent) {
        const Node &p = nodes[i];
        if (!truth(p.v[P_visible]) || p.queued) {
            visible = false;
            break;
        }
        if (def(i).kind == K_CanvasLayer) break;
        u -= p.v[P_position].x;
        v -= p.v[P_position].y;
    }
    bool hit = visible && u >= -area.w && u < area.w && v >= -area.h && v < area.h;
    if (hit && area.circle) {
        u /= area.w;
        v /= area.h;
        hit = u*u + v*v <= 1;
    }
    setTouchHeld(id, hit ? index + 1 : 0);
}
